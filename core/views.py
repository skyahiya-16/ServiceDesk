import csv
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import FileResponse, Http404, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render

from accounts.models import User
from organization.models import Company, Department, Team
from tickets.models import Ticket
from tickets.services import build_analytics_summary, scoped_tickets_for_user


def _csv_cell(value):
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def landing_page(request):
    return render(request, "core/landing_page.html")


def health_check(request):
    connection.ensure_connection()
    return JsonResponse({"status": "ok"})


def _serve_static_root_asset(filename, content_type):
    asset_path = Path(settings.BASE_DIR) / "static" / filename
    if not asset_path.is_file():
        raise Http404()
    return FileResponse(asset_path.open("rb"), content_type=content_type)


def service_worker(request):
    response = _serve_static_root_asset("sw.js", "application/javascript")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"
    return response


def web_manifest(request):
    return _serve_static_root_asset("manifest.webmanifest", "application/manifest+json")


@login_required
def dashboard(request):
    user = request.user
    if user.role not in {"CUSTOMER", "COMPANY_ADMIN", "MANAGER", "AGENT", "SUPER_ADMIN"}:
        return HttpResponseForbidden("You do not have permission to access the dashboard.")

    insights = build_analytics_summary(scoped_tickets_for_user(user))

    if user.role == "SUPER_ADMIN":
        context = {
            "organizations": Company.objects.count(),
            "departmnets": Department.objects.count(),
            "teams": Team.objects.count(),
            "users": User.objects.exclude(role="SUPER_ADMIN").count(),
            "created_tickets": insights["total"],
            "closed_tickets": insights["closed"],
            "insights": insights,
        }
    else:
        context = {
            "open_tickets": insights["open"],
            "assigned_tickets": insights["assigned"],
            "in_progress_tickets": insights["in_progress"],
            "pending_tickets": insights["pending"],
            "resolved_tickets": insights["resolved"],
            "closed_tickets": insights["closed"],
            "insights": insights,
        }

    return render(request, "core/dashboard.html", context)


@login_required
def analytics_report(request):
    if request.user.role not in {"SUPER_ADMIN", "COMPANY_ADMIN", "MANAGER"}:
        return HttpResponseForbidden("Only workspace administrators and managers can view analytics reports.")

    days_raw = (request.GET.get("days") or "all").strip().lower()
    days = days_raw if days_raw in {"7", "30", "90"} else "all"
    qs = scoped_tickets_for_user(request.user)
    summary = build_analytics_summary(qs, days=None if days == "all" else days)
    escalated_tickets = (
        qs.filter(is_escalated=True)
        .select_related("customer_id", "assigned_agent_id", "category_id")
        .order_by("-escalated_at", "-created_at")[:10]
    )

    return render(
        request,
        "core/analytics.html",
        {
            "summary": summary,
            "selected_days": days,
            "escalated_tickets": escalated_tickets,
        },
    )


@login_required
def export_analytics_csv(request):
    if request.user.role not in {"SUPER_ADMIN", "COMPANY_ADMIN", "MANAGER"}:
        return HttpResponseForbidden("Only workspace administrators and managers can export reports.")

    qs = (
        scoped_tickets_for_user(request.user)
        .select_related("company_id", "customer_id", "department_id", "category_id", "assigned_agent_id")
        .order_by("-created_at")
    )

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="servicedesk-tickets-report.csv"'
    response["X-Content-Type-Options"] = "nosniff"

    writer = csv.writer(response)
    writer.writerow(
        [
            "Ticket Number",
            "Organization",
            "Subject",
            "Customer",
            "Department",
            "Category",
            "Priority",
            "Status",
            "Assigned Agent",
            "Escalated",
            "Escalation Level",
            "Created At",
        ]
    )
    for t in qs:
        writer.writerow(
            [
                _csv_cell(t.ticket_number),
                _csv_cell(t.company_id.name if t.company_id_id else ""),
                _csv_cell(t.subject),
                _csv_cell(t.customer_id.get_full_name() if t.customer_id_id else ""),
                _csv_cell(t.department_id.name if t.department_id_id else ""),
                _csv_cell(t.category_id.name if t.category_id_id else ""),
                _csv_cell(t.get_priority_display()),
                _csv_cell(t.get_status_display()),
                _csv_cell(t.assigned_agent_id.get_full_name() if t.assigned_agent_id_id else "Unassigned"),
                _csv_cell("Yes" if t.is_escalated else "No"),
                _csv_cell(t.escalation_level),
                _csv_cell(t.created_at.strftime("%Y-%m-%d %H:%M") if t.created_at else ""),
            ]
        )
    return response
