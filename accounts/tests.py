from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from organization.models import Company, Department


class AccountsViewsTestCase(TestCase):
    def tearDown(self):
        cache.clear()
        super().tearDown()
    def setUp(self):
        self.company_a = Company.objects.create(
            name="Alpha Corp",
            email="alpha@gmail.com",
            phone="9876543210",
            address="Mumbai",
        )
        self.company_b = Company.objects.create(
            name="Beta Corp",
            email="beta@gmail.com",
            phone="9876543211",
            address="Pune",
        )
        self.dept_a = Department.objects.create(company=self.company_a, name="Support")
        self.admin_a = User.objects.create_user(
            email="admina@gmail.com",
            password="Password123",
            first_name="Admin",
            last_name="Alpha",
            phone="9111111111",
            company=self.company_a,
            role=User.Role.COMPANY_ADMIN,
        )
        self.customer_a = User.objects.create_user(
            email="customera@gmail.com",
            password="Password123",
            first_name="Cust",
            last_name="Alpha",
            phone="9111111115",
            company=self.company_a,
            role=User.Role.CUSTOMER,
        )

    def test_login_page_renders_without_seeded_system_master(self):
        res = self.client.get(reverse("login"))
        self.assertEqual(res.status_code, 200)

    def test_landing_page_renders_without_seeded_system_master(self):
        res = self.client.get(reverse("landing_page"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "ServiceDesk")

    def test_unauthenticated_dashboard_redirects_to_login_page(self):
        res = self.client.get(reverse("dashboard"), follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertRedirects(res, f"{reverse('login')}?next={reverse('dashboard')}")

    def test_authenticated_login_page_redirects_to_dashboard(self):
        self.client.force_login(self.admin_a)
        res = self.client.get(reverse("login"))
        self.assertRedirects(res, reverse("dashboard"))

    def test_user_str_returns_email(self):
        self.assertEqual(str(self.admin_a), "admina@gmail.com")

    def test_sign_up_blocks_unauthorized_roles_with_403(self):
        self.client.force_login(self.customer_a)
        res = self.client.get(reverse("sign_up"))
        self.assertEqual(res.status_code, 403)

    def test_company_admin_signup_scopes_user_to_own_company(self):
        self.client.force_login(self.admin_a)
        res = self.client.post(
            reverse("sign_up"),
            {
                "f_name": "new",
                "l_name": "agent",
                "phone": "9222222222",
                "email": "newagent@gmail.com",
                "password": "StrongPass!987",
                "company": str(self.company_b.id),
                "department": str(self.dept_a.id),
                "role": User.Role.AGENT,
            },
        )
        self.assertEqual(res.status_code, 302)
        created = User.objects.get(email="newagent@gmail.com")
        self.assertEqual(created.company, self.company_a)
        self.assertEqual(created.role, User.Role.AGENT)

    def test_login_rate_limits_repeated_failures_and_sets_security_headers(self):
        cache.clear()
        url = reverse("login")
        for _ in range(5):
            res = self.client.post(url, {"email": "admina@gmail.com", "password": "WrongPassword!"})
            self.assertEqual(res.status_code, 200)

        blocked = self.client.post(url, {"email": "admina@gmail.com", "password": "Password123"})
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(blocked.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(blocked.headers.get("Referrer-Policy"), "same-origin")

    def test_sign_up_rejects_weak_common_password(self):
        self.client.force_login(self.admin_a)
        res = self.client.post(
            reverse("sign_up"),
            {
                "f_name": "weak",
                "l_name": "user",
                "phone": "9333333333",
                "email": "weakuser@gmail.com",
                "password": "password",
                "company": str(self.company_a.id),
                "department": str(self.dept_a.id),
                "role": User.Role.AGENT,
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(User.objects.filter(email="weakuser@gmail.com").exists())
