from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import Prefetch, Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import User
from organization.models import Company, Department, Team, TeamMembership


def _strip(value):
    return value.strip() if isinstance(value, str) else ""


def _valid_email(email):
    try:
        validate_email(email)
        return True
    except ValidationError:
        return False


def _valid_phone(phone):
    return len(phone) == 10 and phone.isdigit() and phone[0] in "6789"


def _can_access_company(user, company):
    if user.role == "SUPER_ADMIN":
        return True
    return company is not None and user.company_id == company.id


@login_required
def home(request):
    if request.user.role == "SUPER_ADMIN":
        company = Company.objects.prefetch_related("departments").all()
    elif request.user.role in {"COMPANY_ADMIN", "MANAGER"}:
        if not request.user.company_id:
            return HttpResponseForbidden("No organization associated with your account.")
        company = Company.objects.filter(id=request.user.company_id).prefetch_related("departments").all()
    else:
        return HttpResponseForbidden("You do not have permission to access organization management.")

    return render(request, "organization/home.html", {"company": company})


@login_required
def add_company(request):
    if request.user.role != "SUPER_ADMIN":
        return HttpResponseForbidden("Only Super Admins can create organizations.")

    if request.method == "POST":
        name = _strip(request.POST.get("name")).title()
        email = _strip(request.POST.get("email")).lower()
        phone = _strip(request.POST.get("phone"))
        address = _strip(request.POST.get("address"))

        if not name or not address:
            return render(request, "organization/add_company.html", {"error": "Organization name and address are required."})

        existing_email = Company.objects.filter(email=email).exists()
        existing_phone = Company.objects.filter(phone=phone).exists()

        if existing_email and existing_phone:
            return render(request, "organization/add_company.html", {"error": "An organization with this email and phone number already exists."})
        if existing_email:
            return render(request, "organization/add_company.html", {"error": "An organization with this email already exists."})
        if existing_phone:
            return render(request, "organization/add_company.html", {"error": "An organization with this phone number already exists."})

        if not _valid_email(email):
            return render(request, "organization/add_company.html", {"error": "Please enter a valid email address."})

        if not _valid_phone(phone):
            return render(request, "organization/add_company.html", {"error": "Please enter a valid 10-digit phone number."})

        Company.objects.create(
            name=name,
            email=email,
            phone=phone,
            address=address,
        )

        messages.success(request, f"{name.upper()} Organization Created Successfully!")
        return redirect("home")

    return render(request, "organization/add_company.html")


@login_required
def update_company(request, id):
    if request.user.role != "SUPER_ADMIN":
        return HttpResponseForbidden("Only Super Admins can update organizations.")

    company = get_object_or_404(Company, id=id)
    if request.method == "POST":
        name = _strip(request.POST.get("name")).title()
        email = _strip(request.POST.get("email")).lower()
        phone = _strip(request.POST.get("phone"))
        address = _strip(request.POST.get("address"))

        if not name or not address:
            return render(
                request,
                "organization/update_company.html",
                {"company": company, "error": "Organization name and address are required."},
            )

        existing_email = Company.objects.filter(email=email).exclude(id=id).exists()
        existing_phone = Company.objects.filter(phone=phone).exclude(id=id).exists()

        if existing_email and existing_phone:
            return render(
                request,
                "organization/update_company.html",
                {"company": company, "error": "An organization with this email and phone number already exists."},
            )
        if existing_email:
            return render(
                request,
                "organization/update_company.html",
                {"company": company, "error": "An organization with this email already exists."},
            )
        if existing_phone:
            return render(
                request,
                "organization/update_company.html",
                {"company": company, "error": "An organization with this phone number already exists."},
            )

        if not _valid_email(email):
            return render(
                request,
                "organization/update_company.html",
                {"company": company, "error": "Please enter a valid email address."},
            )

        if not _valid_phone(phone):
            return render(
                request,
                "organization/update_company.html",
                {"company": company, "error": "Please enter a valid 10-digit phone number."},
            )

        company.name = name
        company.email = email
        company.phone = phone
        company.address = address
        company.save()

        messages.success(request, f"{name.upper()} Organization Updated Successfully!")
        return redirect("home")

    return render(request, "organization/update_company.html", {"company": company})


@login_required
@require_POST
def delete_company(request, id):
    if request.user.role != "SUPER_ADMIN":
        return HttpResponseForbidden("Only Super Admins can change organization status.")

    company = get_object_or_404(Company, id=id)
    company.is_active = not company.is_active
    company.save()
    action = "Activated" if company.is_active else "Deactivated"
    messages.success(request, f"{company.name.upper()} Organization {action} Successfully!")
    return redirect("home")


@login_required
def add_department(request):
    user = request.user
    if user.role != "COMPANY_ADMIN" or not user.company_id:
        return HttpResponseForbidden("Only Company Admins can add departments.")

    company = get_object_or_404(Company, id=user.company_id)
    if request.method == "POST":
        name = _strip(request.POST.get("department")).title()
        description = _strip(request.POST.get("description"))

        if not name:
            return render(
                request,
                "organization/add_department.html",
                {"company": company, "error": "Department name is required."},
            )

        existing_department = Department.objects.filter(Q(name__iexact=name) & Q(company=company)).exists()
        if existing_department:
            return render(
                request,
                "organization/add_department.html",
                {"company": company, "error": f"{name} Is Already Exists in {company.name}"},
            )

        Department.objects.create(
            company=company,
            name=name,
            description=description,
        )
        messages.success(request, f"{name} Department Added In {company} Successfully!")
        return redirect("home")

    return render(request, "organization/add_department.html", {"company": company})


@login_required
def update_department(request, id):
    user = request.user
    if user.role != "COMPANY_ADMIN" or not user.company_id:
        return HttpResponseForbidden("Only Company Admins can update departments.")

    department = get_object_or_404(Department, id=id)
    if department.company_id != user.company_id:
        return HttpResponseForbidden("You cannot modify departments of another organization.")

    company = department.company
    if request.method == "POST":
        name = _strip(request.POST.get("department")).title()
        description = _strip(request.POST.get("description"))

        if not name:
            return render(
                request,
                "organization/update_department.html",
                {"department": department, "company": company, "error": "Department name is required."},
            )

        existing_department = Department.objects.filter(Q(name__iexact=name) & Q(company=company)).exclude(id=id).exists()
        if existing_department:
            return render(
                request,
                "organization/update_department.html",
                {"department": department, "company": company, "error": f"{name} Is Already Exists in {company.name}"},
            )

        department.name = name
        department.description = description
        department.save()

        messages.success(request, f"{name} Department of {company} Updated Successfully!")
        return redirect("home")

    return render(request, "organization/update_department.html", {"department": department, "company": company})


@login_required
@require_POST
def delete_department(request, id):
    if request.user.role != "COMPANY_ADMIN" or not request.user.company_id:
        return HttpResponseForbidden("Only Company Admins can delete departments.")

    department = get_object_or_404(Department, id=id)
    if department.company_id != request.user.company_id:
        return HttpResponseForbidden("You cannot delete departments of another organization.")

    department.is_active = False
    department.save()
    messages.success(request, f"{department.name} Department of {department.company} Deleted Successfully!")
    return redirect("home")


@login_required
def add_view_teams(request, id):
    user = request.user
    if user.role not in {"SUPER_ADMIN", "COMPANY_ADMIN", "MANAGER"}:
        return HttpResponseForbidden("You do not have permission to manage teams.")

    departments_prefetch = Prefetch(
        "departments",
        queryset=Department.objects.filter(is_active=True).prefetch_related("teams__team_member_ship__user"),
    )
    company = get_object_or_404(Company.objects.prefetch_related(departments_prefetch), id=id)
    if not _can_access_company(user, company):
        return HttpResponseForbidden("You cannot access teams of another organization.")

    if request.method == "POST":
        if user.role not in {"COMPANY_ADMIN", "MANAGER"}:
            return HttpResponseForbidden("You do not have permission to create teams.")

        department_id = request.POST.get("department")
        department = Department.objects.filter(id=department_id, company=company, is_active=True).first()
        name = _strip(request.POST.get("name")).title()
        description = _strip(request.POST.get("description"))

        if not department or not name:
            messages.error(request, "Valid department and team name are required.")
            return redirect("add_view_teams", id)

        existing_team = Team.objects.filter(Q(name__iexact=name) & Q(department_id=department)).exists()
        if existing_team:
            messages.error(request, f"{name} Already Exists In {department.name}")
            return redirect("add_view_teams", id)

        Team.objects.create(
            department_id=department,
            name=name,
            description=description,
        )

        messages.success(request, f"{name} Added In {department.name} Successfully!")
        return redirect("add_view_teams", id)

    return render(request, "organization/teams.html", {"company": company})


@login_required
def add_team_member(request, id):
    user = request.user
    if user.role not in {"COMPANY_ADMIN", "MANAGER"}:
        return HttpResponseForbidden("You do not have permission to manage team members.")

    team = get_object_or_404(Team.objects.select_related("department_id__company"), id=id)
    company = team.department_id.company
    if not _can_access_company(user, company):
        return HttpResponseForbidden("You cannot manage team members of another organization.")

    department = team.department_id
    users = User.objects.filter(role="AGENT", company=company, department=department, is_active=True)

    context = {
        "team": team,
        "users": users,
        "department": department,
    }

    if request.method == "POST":
        member_id = request.POST.get("name")
        member = User.objects.filter(id=member_id, company=company, role="AGENT", is_active=True).first()
        designation = _strip(request.POST.get("designation"))

        if not member or not designation:
            return render(
                request,
                "organization/team_members.html",
                {"context": context, "error": "Please select a valid agent and enter a designation."},
            )

        existing_user = TeamMembership.objects.filter(user=member).first()
        if existing_user:
            return render(
                request,
                "organization/team_members.html",
                {
                    "context": context,
                    "error": f"{member.get_full_name()} is already a member of {existing_user.team.name}.",
                },
            )

        TeamMembership.objects.create(
            team=team,
            user=member,
            designation=designation,
        )

        messages.success(request, f"{member.get_full_name()} added to {team.name}.")
        return redirect("add_view_teams", company.id)

    return render(request, "organization/team_members.html", {"context": context})
