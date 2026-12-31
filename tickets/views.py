import os
import re
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.timesince import timesince
from django.views.decorators.http import require_POST

from accounts.models import User
from organization.models import Company, Department, Team, TeamMembership
from tickets.models import Notification, Ticket, TicketAttachment, TicketCategory, TicketComment
from tickets.services import (
    can_access_ticket as _can_access_ticket,
    notify_users as _notify_users,
    perform_ticket_escalation,
    scoped_tickets_for_user,
)

ALLOWED_ATTACHMENT_EXTS = {".png", ".jpeg", ".jpg", ".pdf"}
MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024  # 5 MB per file
MAX_ATTACHMENTS_PER_TICKET = 5
VALID_TICKET_STATUSES = {choice[0] for choice in Ticket.Status.choices}
VALID_TICKET_PRIORITIES = {choice[0] for choice in Ticket.Priority.choices}


def _strip(value):
    return value.strip() if isinstance(value, str) else ""


def _safe_filename(name):
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(name or "attachment")).strip("._")
    return cleaned or "attachment"


def _can_access_company(user, company):
    if user.role == "SUPER_ADMIN":
        return True
    return company is not None and user.company_id == company.id


@login_required
def view_ticket_categories(request, id):
    user = request.user
    if user.role not in {"SUPER_ADMIN", "COMPANY_ADMIN", "MANAGER", "AGENT"}:
        return HttpResponseForbidden("You do not have permission to view ticket categories.")
    company = get_object_or_404(Company, id=id)
    if not _can_access_company(user, company):
        return HttpResponseForbidden("You do not have permission to view categories for this company.")

    context = {
        "company": company,
        "categories": TicketCategory.objects.filter(company_id=company.id).order_by("id"),
    }
    return render(request, "tickets/view_tickets_category.html", {"context": context})


@login_required
def add_ticket_category(request, id):
    user = request.user
    if user.role not in {"COMPANY_ADMIN", "MANAGER"}:
        return HttpResponseForbidden("You do not have permission to add ticket categories.")
    company = get_object_or_404(Company, id=id)
    if not _can_access_company(user, company):
        return HttpResponseForbidden("You do not have permission to add categories for this company.")

    if request.method == "POST":
        name = _strip(request.POST.get("name")).title()
        description = _strip(request.POST.get("description"))

        if not name:
            return render(
                request,
                "tickets/add_ticket_category.html",
                {"error": "Category name is required.", "id": id},
            )

        existing_category = TicketCategory.objects.filter(Q(name__iexact=name) & Q(company_id=company)).exists()
        if existing_category:
            return render(
                request,
                "tickets/add_ticket_category.html",
                {"error": f"{name} category already exists in {company.name}.", "id": id},
            )

        TicketCategory.objects.create(
            name=name,
            description=description,
            company_id=company,
        )

        messages.success(request, f"{name} category added for {company.name}.")
        return redirect("view_ticket_categories", id)
    return render(request, "tickets/add_ticket_category.html", {"id": id})


@login_required
def create_tickets(request):
    user = request.user
    if user.role not in {"COMPANY_ADMIN", "MANAGER", "AGENT", "CUSTOMER"}:
        return HttpResponseForbidden("You do not have permission to create tickets.")

    company = Company.objects.filter(id=user.company_id).first()
    if company is None:
        return HttpResponseForbidden("No company associated with your account.")

    customers = User.objects.filter(role="CUSTOMER", company=company, is_active=True)
    categories = TicketCategory.objects.filter(company_id=company).order_by("id")
    context = {
        "company": company,
        "customers": customers,
        "categories": categories,
        "priorities": Ticket.Priority.choices,
    }

    if request.method == "POST":
        customer_raw = request.POST.get("customer")
        if user.role == "CUSTOMER":
            customer_obj = user
        else:
            customer_obj = User.objects.filter(id=customer_raw, company=company, role="CUSTOMER", is_active=True).first()

        category_obj = TicketCategory.objects.filter(id=request.POST.get("category"), company_id=company).first()
        subject = _strip(request.POST.get("subject"))
        description = _strip(request.POST.get("description"))
        priority = request.POST.get("priority") or Ticket.Priority.MEDIUM
        filename = _strip(request.POST.get("filename"))
        files = request.FILES.getlist("file")

        def render_error(error_msg):
            context.update(
                {
                    "customer_id": customer_obj,
                    "category_id": category_obj,
                    "subject": subject,
                    "description": description,
                    "priority": priority,
                    "filename": filename,
                }
            )
            return render(request, "tickets/create_tickets.html", {"context": context, "error": error_msg})

        if not customer_obj or not category_obj or not subject or priority not in VALID_TICKET_PRIORITIES:
            return render_error("Please provide valid customer, category, subject, and priority.")

        if len(files) > MAX_ATTACHMENTS_PER_TICKET:
            return render_error(f"You can upload at most {MAX_ATTACHMENTS_PER_TICKET} files per ticket.")

        for uploaded in files:
            ext = os.path.splitext(uploaded.name)[1].lower()
            if ext not in ALLOWED_ATTACHMENT_EXTS:
                return render_error("Only PNG, JPG, JPEG, and PDF files are supported.")
            if uploaded.size > MAX_ATTACHMENT_BYTES:
                return render_error("Each uploaded file must be 5 MB or smaller.")

        ticket_count = Ticket.objects.filter(company_id=company).count()
        ticket_number = f"TKT-{company.name}-{ticket_count + 1}"

        ticket_obj = Ticket.objects.create(
            ticket_number=ticket_number,
            company_id=company,
            customer_id=customer_obj,
            category_id=category_obj,
            subject=subject,
            description=description,
            priority=priority,
        )

        for uploaded in files:
            safe_label = _safe_filename(filename or os.path.splitext(uploaded.name)[0])
            TicketAttachment.objects.create(
                ticket=ticket_obj,
                uploaded_by=request.user,
                file=uploaded,
                filename=safe_label[:150],
                file_size=uploaded.size,
            )

        company_staff = list(
            User.objects.filter(company=company, role__in=["COMPANY_ADMIN", "MANAGER"], is_active=True)
        )
        _notify_users(
            [*company_staff, customer_obj],
            ticket=ticket_obj,
            title=f"New Ticket {ticket_number}",
            message=f"{subject[:90]} ({ticket_obj.get_priority_display()})",
            kind=Notification.Kind.CREATED,
            exclude_user=request.user,
        )

        messages.success(
            request,
            f"Ticket {ticket_number} created for {customer_obj.get_full_name()}.",
        )
        if user.role == "AGENT":
            return redirect("view_assigned_tickets")
        return redirect("view_ticket", ticket_obj.id)

    return render(request, "tickets/create_tickets.html", {"context": context})


@login_required
def view_assigned_tickets(request):
    if request.user.role not in {"CUSTOMER", "COMPANY_ADMIN", "MANAGER", "AGENT", "SUPER_ADMIN"}:
        return HttpResponseForbidden("You do not have permission to view tickets.")

    tickets = scoped_tickets_for_user(request.user).select_related(
        "customer_id", "department_id", "category_id", "assigned_agent_id"
    )
    if request.user.role == "SUPER_ADMIN":
        tickets = tickets.order_by("id", "company_id")
    else:
        tickets = tickets.order_by("id")

    return render(request, "tickets/view_assigned_tickets.html", {"tickets": tickets})


@login_required
def view_ticket(request, id):
    ticket_obj = get_object_or_404(Ticket, id=id)
    if not _can_access_ticket(request.user, ticket_obj):
        return HttpResponseForbidden("You do not have permission to view this ticket.")

    ticket = Ticket.objects.filter(id=ticket_obj.id).prefetch_related("tkt_attachment", "tkt_comment__user")
    return render(request, "tickets/view_ticket.html", {"ticket": ticket})


@login_required
def download_attachment(request, id):
    attachment = get_object_or_404(TicketAttachment.objects.select_related("ticket__customer_id"), id=id)
    if not _can_access_ticket(request.user, attachment.ticket):
        return HttpResponseForbidden("You do not have permission to download this attachment.")

    original_name = attachment.file.name
    extension = os.path.splitext(original_name)[1].lower()
    if extension not in ALLOWED_ATTACHMENT_EXTS:
        extension = ""
    safe_base = _safe_filename(attachment.filename)
    safe_customer = _safe_filename(attachment.ticket.customer_id.first_name)
    custom_name = f"{safe_base}-{safe_customer}-{attachment.ticket.customer_id.id}{extension}"

    inline = request.GET.get("inline") == "1" and extension in {".png", ".jpeg", ".jpg", ".pdf"}
    response = FileResponse(attachment.file.open("rb"), as_attachment=not inline, filename=custom_name)
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
def assign_to_agents(request, id):
    if request.user.role not in {"COMPANY_ADMIN", "MANAGER"}:
        return HttpResponseForbidden("You do not have permission to assign tickets.")

    company = request.user.company
    ticket = get_object_or_404(Ticket, id=id)
    if not _can_access_company(request.user, ticket.company_id):
        return HttpResponseForbidden("You do not have permission to assign tickets for another company.")

    departments = Department.objects.filter(company=company.id, is_active=True)
    priorities = Ticket.Priority.choices
    context = {
        "ticket": ticket,
        "departments": departments,
        "priorities": priorities,
    }

    if request.method == "POST":
        department_id = request.POST.get("department")
        team_id = request.POST.get("team")
        agent_id = request.POST.get("agent")
        priority = request.POST.get("priority")

        department = Department.objects.filter(id=department_id, company=company, is_active=True).first()
        if not department:
            return render(request, "tickets/assign_to_agents.html", {**context, "error": "Invalid department selected."})

        team = Team.objects.filter(id=team_id, department_id=department, is_active=True).first()
        if not team:
            return render(request, "tickets/assign_to_agents.html", {**context, "error": "Invalid team selected."})

        agent = User.objects.filter(id=agent_id, company=company, role="AGENT", is_active=True).first()
        if not agent or not TeamMembership.objects.filter(team=team, user=agent, is_active=True).exists():
            return render(request, "tickets/assign_to_agents.html", {**context, "error": "Invalid agent selected."})

        ticket.department_id = department
        ticket.assigned_team_id = team
        ticket.assigned_agent_id = agent
        if priority in VALID_TICKET_PRIORITIES:
            ticket.priority = priority
        ticket.status = Ticket.Status.ASSIGNED
        ticket.save()

        _notify_users(
            [agent, ticket.customer_id],
            ticket=ticket,
            title=f"Ticket Assigned: {ticket.ticket_number}",
            message=f"Assigned to {agent.get_full_name()} ({team.name})",
            kind=Notification.Kind.ASSIGNED,
            exclude_user=request.user,
        )

        messages.success(request, f"Ticket {ticket.ticket_number} assigned to {agent.get_full_name()}.")
        return redirect("view_assigned_tickets")

    return render(request, "tickets/assign_to_agents.html", context)


@login_required
def get_department_teams(request):
    if request.user.role not in {"SUPER_ADMIN", "COMPANY_ADMIN", "MANAGER"}:
        return JsonResponse({"error": "Forbidden"}, status=403)

    department_id = request.GET.get("department_id")
    if not department_id or not str(department_id).isdigit():
        return JsonResponse({"teams": []})

    qs = Department.objects.filter(id=int(department_id), is_active=True)
    if request.user.role != "SUPER_ADMIN":
        qs = qs.filter(company=request.user.company)
    department = qs.first()
    if not department:
        return JsonResponse({"teams": []})

    teams = Team.objects.filter(department_id=department.id, is_active=True).values("id", "name")
    return JsonResponse({"teams": list(teams)})


@login_required
def get_team_agents(request):
    if request.user.role not in {"SUPER_ADMIN", "COMPANY_ADMIN", "MANAGER"}:
        return JsonResponse({"error": "Forbidden"}, status=403)

    department_id = request.GET.get("department_id")
    team_id = request.GET.get("team_id")
    if not department_id or not team_id or not str(department_id).isdigit() or not str(team_id).isdigit():
        return JsonResponse({"agents": []})

    qs = Team.objects.filter(id=int(team_id), department_id=int(department_id), is_active=True)
    if request.user.role != "SUPER_ADMIN":
        qs = qs.filter(department_id__company=request.user.company)
    team = qs.first()
    if not team:
        return JsonResponse({"agents": []})

    agents = TeamMembership.objects.filter(
        team_id=team.id,
        user_id__role="AGENT",
        is_active=True,
    ).values("user_id__id", "user_id__first_name", "user_id__last_name")
    return JsonResponse({"agents": list(agents)})


@login_required
def ticket_comment(request, id):
    user = request.user
    ticket = get_object_or_404(Ticket, id=id)
    if user.role != "AGENT" or not _can_access_ticket(user, ticket):
        return HttpResponseForbidden("You do not have permission to comment on this ticket.")

    context = {
        "ticket": ticket,
        "status": Ticket.Status.choices,
    }

    if request.method == "POST":
        status = request.POST.get("status") or ticket.status
        comment = _strip(request.POST.get("comment"))
        if not comment or status not in VALID_TICKET_STATUSES:
            return render(
                request,
                "tickets/ticket_comment.html",
                {"context": context, "error": "Please provide a valid status and comment."},
            )

        TicketComment.objects.create(
            ticket=ticket,
            user=user,
            comment=comment,
        )

        ticket.status = status
        ticket.save()

        company_staff = list(
            User.objects.filter(company=ticket.company_id, role__in=["COMPANY_ADMIN", "MANAGER"], is_active=True)
        )
        _notify_users(
            [ticket.customer_id, *company_staff],
            ticket=ticket,
            title=f"{ticket.ticket_number} Updated ({ticket.get_status_display()})",
            message=comment[:160],
            kind=Notification.Kind.STATUS_CHANGED,
            exclude_user=user,
        )

        messages.success(request, f"Update posted for {ticket.ticket_number}.")
        return redirect("view_assigned_tickets")

    return render(request, "tickets/ticket_comment.html", {"context": context})


@login_required
def escalate_ticket(request, id):
    ticket = get_object_or_404(Ticket, id=id)
    if not _can_access_ticket(request.user, ticket):
        return HttpResponseForbidden("You do not have permission to escalate this ticket.")

    if request.method == "POST":
        reason = _strip(request.POST.get("reason"))
        try:
            level = int(request.POST.get("level") or 1)
        except (TypeError, ValueError):
            level = 1

        try:
            perform_ticket_escalation(ticket, request.user, reason=reason, level=level)
        except ValueError as exc:
            return render(
                request,
                "tickets/escalate_ticket.html",
                {"ticket": ticket, "error": str(exc)},
            )

        messages.warning(request, f"Ticket {ticket.ticket_number} escalated (Level {ticket.escalation_level}).")
        return redirect("view_ticket", ticket.id)

    return render(request, "tickets/escalate_ticket.html", {"ticket": ticket})


@login_required
def notifications_feed(request):
    qs = Notification.objects.filter(recipient=request.user).select_related("ticket")
    unread_count = qs.filter(is_read=False).count()
    items = []
    for n in qs[:15]:
        items.append(
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "kind": n.kind,
                "is_read": n.is_read,
                "ticket_id": n.ticket_id,
                "ticket_url": reverse("view_ticket", args=[n.ticket_id]) if n.ticket_id else reverse("dashboard"),
                "time_ago": f"{timesince(n.created_at)} ago",
                "created_at": n.created_at.isoformat(),
            }
        )
    return JsonResponse({"unread_count": unread_count, "notifications": items})


@login_required
@require_POST
def mark_notification_read(request, id):
    notification = get_object_or_404(Notification, id=id, recipient=request.user)
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=["is_read"])
    return JsonResponse({"ok": True})


@login_required
@require_POST
def mark_all_notifications_read(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    return JsonResponse({"ok": True})
