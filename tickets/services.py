from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Count, Q
from django.utils import timezone

from accounts.models import User
from tickets.models import Notification, Ticket, TicketComment

_PRIORITY_RANK = {
    Ticket.Priority.LOW: 1,
    Ticket.Priority.MEDIUM: 2,
    Ticket.Priority.HIGH: 3,
    Ticket.Priority.URGENT: 4,
}


def scoped_tickets_for_user(user):
    """Return tickets visible to the given authenticated user's role and tenant."""
    if not user or not user.is_authenticated:
        return Ticket.objects.none()
    if user.role == "SUPER_ADMIN":
        return Ticket.objects.all()
    if user.role in {"COMPANY_ADMIN", "MANAGER"}:
        return Ticket.objects.filter(company_id=user.company)
    if user.role == "AGENT":
        return Ticket.objects.filter(assigned_agent_id=user.id)
    if user.role == "CUSTOMER":
        return Ticket.objects.filter(customer_id=user.id, company_id=user.company)
    return Ticket.objects.none()


def can_access_ticket(user, ticket):
    """Verify object-level read access for a single ticket."""
    if not user or not user.is_authenticated or ticket is None:
        return False
    if user.role == "SUPER_ADMIN":
        return True
    if user.role in {"COMPANY_ADMIN", "MANAGER"}:
        return ticket.company_id_id == user.company_id
    if user.role == "AGENT":
        return ticket.assigned_agent_id_id == user.id
    if user.role == "CUSTOMER":
        return ticket.customer_id_id == user.id and ticket.company_id_id == user.company_id
    return False


def notify_users(recipients, *, ticket, title, message, kind, exclude_user=None):
    """Persist real-time notification records and dispatch optional email alerts."""
    seen_ids = set()
    exclude_id = exclude_user.id if exclude_user else None
    batch = []
    email_targets = []

    for recipient in recipients:
        if not recipient or not recipient.is_active:
            continue
        if recipient.id == exclude_id or recipient.id in seen_ids:
            continue
        seen_ids.add(recipient.id)
        batch.append(
            Notification(
                recipient=recipient,
                ticket=ticket,
                title=title[:150],
                message=message[:255],
                kind=kind,
            )
        )
        if recipient.email:
            email_targets.append(recipient.email)

    if batch:
        Notification.objects.bulk_create(batch)

    if email_targets and getattr(settings, "EMAIL_NOTIFICATIONS_ENABLED", True):
        subject = f"[ServiceDesk] {title}"
        body_lines = [
            title,
            "",
            message,
            "",
        ]
        if ticket is not None:
            body_lines.extend(
                [
                    f"Ticket: {ticket.ticket_number}",
                    f"Subject: {ticket.subject}",
                    f"Status: {ticket.get_status_display()}",
                    f"Priority: {ticket.get_priority_display()}",
                ]
            )
        try:
            send_mail(
                subject=subject[:180],
                message="\n".join(body_lines),
                from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "ServiceDesk <noreply@servicedesk.local>"),
                recipient_list=email_targets,
                fail_silently=True,
            )
        except Exception:
            pass


def perform_ticket_escalation(ticket, actor, reason, level=1):
    """Escalate a support ticket, upgrade priority if needed, log audit comment, and notify."""
    cleaned_reason = (reason or "").strip()
    if not cleaned_reason:
        raise ValueError("Escalation reason is required.")
    if ticket.status == Ticket.Status.CLOSED:
        raise ValueError("Closed tickets cannot be escalated.")

    target_level = 2 if int(level) >= 2 else 1
    next_level = max(ticket.escalation_level or 0, target_level)

    min_priority = Ticket.Priority.URGENT if next_level >= 2 else Ticket.Priority.HIGH
    if _PRIORITY_RANK.get(ticket.priority, 0) < _PRIORITY_RANK[min_priority]:
        ticket.priority = min_priority

    ticket.is_escalated = True
    ticket.escalation_level = next_level
    ticket.escalation_reason = cleaned_reason[:255]
    ticket.escalated_at = timezone.now()
    ticket.escalated_by = actor
    ticket.save()

    level_label = "Urgent Executive Escalation" if next_level >= 2 else "Manager Escalation"
    TicketComment.objects.create(
        ticket=ticket,
        user=actor,
        comment=f"[{level_label} - L{next_level}] {cleaned_reason}",
    )

    company_staff = list(
        User.objects.filter(
            company=ticket.company_id,
            role__in=["COMPANY_ADMIN", "MANAGER"],
            is_active=True,
        )
    )
    recipients = [*company_staff, ticket.assigned_agent_id, ticket.customer_id]
    notify_users(
        recipients,
        ticket=ticket,
        title=f"Ticket Escalated (L{next_level}): {ticket.ticket_number}",
        message=cleaned_reason[:200],
        kind=Notification.Kind.ESCALATED,
        exclude_user=actor,
    )
    return ticket


def build_analytics_summary(tickets_qs, days=None):
    """Compute aggregate counts, breakdowns, and percentages for dashboard and reporting."""
    qs = tickets_qs
    if days and str(days).isdigit():
        cutoff = timezone.now() - timedelta(days=int(days))
        qs = qs.filter(created_at__gte=cutoff)

    total = qs.count()
    status_counts = {
        key: qs.filter(status=key).count()
        for key, _label in Ticket.Status.choices
    }
    resolved_total = status_counts[Ticket.Status.RESOLVED] + status_counts[Ticket.Status.CLOSED]
    escalated_count = qs.filter(is_escalated=True).count()
    unassigned_count = qs.filter(assigned_agent_id__isnull=True).exclude(
        status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED]
    ).count()
    active_backlog = total - resolved_total

    resolution_rate = round((resolved_total / total) * 100, 1) if total else 0.0
    escalation_rate = round((escalated_count / total) * 100, 1) if total else 0.0

    def _with_pct(rows, label_key, total_count):
        out = []
        for row in rows:
            cnt = row["count"]
            out.append(
                {
                    "label": row[label_key] or "Unassigned",
                    "count": cnt,
                    "pct": round((cnt / total_count) * 100, 1) if total_count else 0.0,
                }
            )
        return out

    priority_map = dict(Ticket.Priority.choices)
    priority_rows = (
        qs.values("priority")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    by_priority = [
        {
            "key": r["priority"],
            "label": priority_map.get(r["priority"], r["priority"]),
            "count": r["count"],
            "pct": round((r["count"] / total) * 100, 1) if total else 0.0,
        }
        for r in priority_rows
    ]

    by_category = _with_pct(
        qs.values("category_id__name").annotate(count=Count("id")).order_by("-count")[:8],
        "category_id__name",
        total,
    )
    by_department = _with_pct(
        qs.values("department_id__name").annotate(count=Count("id")).order_by("-count")[:8],
        "department_id__name",
        total,
    )

    agent_rows = (
        qs.filter(assigned_agent_id__isnull=False)
        .values(
            "assigned_agent_id",
            "assigned_agent_id__first_name",
            "assigned_agent_id__last_name",
        )
        .annotate(
            total=Count("id"),
            resolved=Count("id", filter=Q(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED])),
            escalated=Count("id", filter=Q(is_escalated=True)),
        )
        .order_by("-total")[:10]
    )
    agent_workload = [
        {
            "agent": f"{r['assigned_agent_id__first_name']} {r['assigned_agent_id__last_name']}".strip(),
            "total": r["total"],
            "resolved": r["resolved"],
            "escalated": r["escalated"],
        }
        for r in agent_rows
    ]

    return {
        "total": total,
        "open": status_counts[Ticket.Status.OPEN],
        "assigned": status_counts[Ticket.Status.ASSIGNED],
        "in_progress": status_counts[Ticket.Status.IN_PROGRESS],
        "pending": status_counts[Ticket.Status.PENDING],
        "resolved": status_counts[Ticket.Status.RESOLVED],
        "closed": status_counts[Ticket.Status.CLOSED],
        "resolved_total": resolved_total,
        "active_backlog": active_backlog,
        "escalated": escalated_count,
        "unassigned": unassigned_count,
        "resolution_rate": resolution_rate,
        "escalation_rate": escalation_rate,
        "by_priority": by_priority,
        "by_category": by_category,
        "by_department": by_department,
        "agent_workload": agent_workload,
    }
