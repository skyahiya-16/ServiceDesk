import hashlib
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render

from accounts.models import User
from organization.models import Company, Department

LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCKOUT_SECONDS = 300


def _strip(value):
    return value.strip() if isinstance(value, str) else ""


def _rate_limit_keys(request, email):
    ip = request.META.get("REMOTE_ADDR") or "unknown"
    digest = hashlib.sha256(f"{ip}:{email}".encode("utf-8")).hexdigest()[:32]
    return f"login_fail:{digest}", f"login_ip_fail:{hashlib.sha256(ip.encode('utf-8')).hexdigest()[:32]}"


def login(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        email = _strip(request.POST.get("email")).lower()
        password = _strip(request.POST.get("password"))
        pair_key, ip_key = _rate_limit_keys(request, email)

        if (cache.get(pair_key, 0) >= LOGIN_MAX_ATTEMPTS) or (cache.get(ip_key, 0) >= LOGIN_MAX_ATTEMPTS * 3):
            return render(
                request,
                "accounts/login.html",
                {"error": "Too many failed login attempts. Please wait 5 minutes and try again."},
                status=429,
            )

        user = authenticate(request=request, email=email, password=password)
        if user is None:
            cache.set(pair_key, cache.get(pair_key, 0) + 1, LOGIN_LOCKOUT_SECONDS)
            cache.set(ip_key, cache.get(ip_key, 0) + 1, LOGIN_LOCKOUT_SECONDS)
            return render(request, "accounts/login.html", {"error": "Invalid Email or Password."})

        cache.delete(pair_key)
        cache.delete(ip_key)
        auth_login(request, user)
        return redirect("dashboard")

    return render(request, "accounts/login.html")


@login_required
def logout(request):
    auth_logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("login")


@login_required
def sign_up(request):
    if request.user.role not in {"SUPER_ADMIN", "COMPANY_ADMIN", "MANAGER"}:
        return HttpResponseForbidden("You do not have permission to create users.")

    if request.user.role == "SUPER_ADMIN":
        roles = User.Role.choices[1]
        companies = Company.objects.all()
        context = {
            "roles": roles,
            "companies": companies,
        }
        allowed_roles = {User.Role.COMPANY_ADMIN}
    else:
        if request.user.role == "COMPANY_ADMIN":
            roles = User.Role.choices[2:]
        else:
            roles = User.Role.choices[3:]
        allowed_roles = {choice[0] for choice in roles}
        context = {
            "roles": roles,
            "departments": Department.objects.filter(is_active=True, company=request.user.company).all(),
        }

    if request.method == "POST":
        f_name = _strip(request.POST.get("f_name"))
        l_name = _strip(request.POST.get("l_name"))
        phone = _strip(request.POST.get("phone"))
        email = _strip(request.POST.get("email")).lower()
        password = _strip(request.POST.get("password"))
        role = request.POST.get("role")

        if request.user.role == "SUPER_ADMIN":
            company = Company.objects.filter(id=request.POST.get("company")).first()
        else:
            company = request.user.company

        if company is None:
            return render(request, "accounts/signup.html", {"context": context, "error": "Please select a valid organization."})

        if role not in allowed_roles:
            return render(request, "accounts/signup.html", {"context": context, "error": "Please select a valid user role."})

        if not f_name or not l_name:
            return render(
                request,
                "accounts/signup.html",
                {"context": context, "error": "First name and last name are required."},
            )

        if request.user.role == "SUPER_ADMIN":
            existing_admin = User.objects.filter(role="COMPANY_ADMIN", company=company).first()
            if existing_admin:
                return render(
                    request,
                    "accounts/signup.html",
                    {
                        "context": context,
                        "error": f"{existing_admin.first_name} {existing_admin.last_name} is already the Company Admin for {company.name}.",
                    },
                )
            department = None
        else:
            department_id = request.POST.get("department")
            department = Department.objects.filter(id=department_id, company=company, is_active=True).first()

        if User.objects.filter(email=email).exists():
            return render(request, "accounts/signup.html", {"context": context, "error": "An account with this email already exists."})

        try:
            validate_email(email)
        except ValidationError:
            return render(request, "accounts/signup.html", {"context": context, "error": "Please enter a valid email address."})

        if User.objects.filter(phone=phone).exists():
            return render(request, "accounts/signup.html", {"context": context, "error": "An account with this phone number already exists."})

        if len(phone) != 10 or not phone.isdigit():
            return render(
                request,
                "accounts/signup.html",
                {"context": context, "error": "Phone number must contain exactly 10 digits."},
            )
        if phone[0] not in "6789":
            return render(request, "accounts/signup.html", {"context": context, "error": "Please enter a valid 10-digit phone number."})

        try:
            validate_password(password, user=User(email=email, first_name=f_name, last_name=l_name))
        except ValidationError as exc:
            return render(request, "accounts/signup.html", {"context": context, "error": " ".join(exc.messages)})

        if request.user.role == "SUPER_ADMIN":
            User.objects.create_user(
                first_name=f_name.capitalize(),
                last_name=l_name.capitalize(),
                phone=phone,
                email=email,
                password=password,
                company=company,
                role=role,
            )
            messages.success(
                request,
                f"{f_name.capitalize()} {l_name.capitalize()} added as Company Admin for {company.name}.",
            )
        else:
            User.objects.create_user(
                first_name=f_name.capitalize(),
                last_name=l_name.capitalize(),
                phone=phone,
                email=email,
                password=password,
                company=company,
                department=department,
                role=role,
            )
            messages.success(
                request,
                f"{f_name.capitalize()} {l_name.capitalize()} added to {company.name}.",
            )

        return redirect("dashboard")

    return render(request, "accounts/signup.html", {"context": context})
