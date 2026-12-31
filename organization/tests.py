from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from organization.models import Company, Department, Team


class OrganizationSecurityTestCase(TestCase):
    def setUp(self):
        self.company_a = Company.objects.create(
            name="IB Products",
            email="ib@gmail.com",
            phone="9876543210",
            address="Mumbai",
        )
        self.company_b = Company.objects.create(
            name="Other Corp",
            email="other@gmail.com",
            phone="9876543211",
            address="Delhi",
        )
        self.dept_a = Department.objects.create(company=self.company_a, name="IT Support")
        self.dept_b = Department.objects.create(company=self.company_b, name="Security")
        self.team_b = Team.objects.create(department_id=self.dept_b, name="Blue Team")

        self.admin_a = User.objects.create_user(
            email="admina@gmail.com",
            password="StrongPass!987",
            first_name="Ismail",
            last_name="Shah",
            phone="9111111111",
            company=self.company_a,
            role=User.Role.COMPANY_ADMIN,
        )
        self.agent_b = User.objects.create_user(
            email="agentb@gmail.com",
            password="StrongPass!987",
            first_name="Agent",
            last_name="Beta",
            phone="9111111112",
            company=self.company_b,
            department=self.dept_b,
            role=User.Role.AGENT,
        )
        self.super_admin = User.objects.create_superuser(
            email="root@gmail.com",
            password="StrongPass!987",
            first_name="Root",
            last_name="Admin",
            phone="9111111113",
        )

    def test_cross_company_department_and_team_actions_are_blocked(self):
        self.client.force_login(self.admin_a)

        self.assertEqual(self.client.get(reverse("update_department", args=[self.dept_b.id])).status_code, 403)
        self.assertEqual(self.client.post(reverse("delete_department", args=[self.dept_b.id])).status_code, 403)
        self.assertEqual(self.client.get(reverse("add_view_teams", args=[self.company_b.id])).status_code, 403)
        self.assertEqual(self.client.get(reverse("add_team_member", args=[self.team_b.id])).status_code, 403)

        self.dept_b.refresh_from_db()
        self.assertTrue(self.dept_b.is_active)

    def test_destructive_toggle_endpoints_reject_get_requests(self):
        self.client.force_login(self.super_admin)
        self.assertEqual(self.client.get(reverse("delete_company", args=[self.company_a.id])).status_code, 405)

        self.client.force_login(self.admin_a)
        self.assertEqual(self.client.get(reverse("delete_department", args=[self.dept_a.id])).status_code, 405)

    def test_agent_cannot_access_organization_home(self):
        self.client.force_login(self.agent_b)
        self.assertEqual(self.client.get(reverse("home")).status_code, 403)
