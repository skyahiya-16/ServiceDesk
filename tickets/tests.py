import tempfile
from unittest.mock import patch
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from organization.models import Company, Department, Team, TeamMembership
from tickets.models import Notification, Ticket, TicketAttachment, TicketCategory, TicketComment


class TicketViewsTestCase(TestCase):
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

        self.dept_a = Department.objects.create(company=self.company_a, name="IT Support")
        self.dept_b = Department.objects.create(company=self.company_b, name="IT Ops")

        self.team_a = Team.objects.create(department_id=self.dept_a, name="Tier 1")
        self.team_b = Team.objects.create(department_id=self.dept_b, name="Tier 2")

        self.admin_a = User.objects.create_user(
            email="admina@gmail.com",
            password="Password123",
            first_name="Admin",
            last_name="Alpha",
            phone="9111111111",
            company=self.company_a,
            role=User.Role.COMPANY_ADMIN,
        )
        self.manager_a = User.objects.create_user(
            email="managera@gmail.com",
            password="Password123",
            first_name="Manager",
            last_name="Alpha",
            phone="9111111112",
            company=self.company_a,
            department=self.dept_a,
            role=User.Role.MANAGER,
        )
        self.agent_a = User.objects.create_user(
            email="agenta@gmail.com",
            password="Password123",
            first_name="Agent",
            last_name="Alpha",
            phone="9111111113",
            company=self.company_a,
            department=self.dept_a,
            role=User.Role.AGENT,
        )
        self.other_agent_a = User.objects.create_user(
            email="agent2a@gmail.com",
            password="Password123",
            first_name="Other",
            last_name="Agent",
            phone="9111111114",
            company=self.company_a,
            department=self.dept_a,
            role=User.Role.AGENT,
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
        self.customer_b = User.objects.create_user(
            email="customerb@gmail.com",
            password="Password123",
            first_name="Cust",
            last_name="Beta",
            phone="9111111116",
            company=self.company_b,
            role=User.Role.CUSTOMER,
        )

        TeamMembership.objects.create(team=self.team_a, user=self.agent_a, designation="Support Engineer")

        self.cat_a = TicketCategory.objects.create(name="Network", company_id=self.company_a)
        self.ticket_a = Ticket.objects.create(
            ticket_number="TKT-Alpha Corp-1",
            company_id=self.company_a,
            customer_id=self.customer_a,
            department_id=self.dept_a,
            category_id=self.cat_a,
            assigned_team_id=self.team_a,
            assigned_agent_id=self.agent_a,
            subject="VPN disconnected",
            description="Cannot connect to VPN",
            priority=Ticket.Priority.HIGH,
        )

    def test_ajax_department_teams_and_team_agents_return_expected_json(self):
        self.client.force_login(self.manager_a)

        res_teams = self.client.get(reverse("get_department_teams"), {"department_id": self.dept_a.id})
        self.assertEqual(res_teams.status_code, 200)
        self.assertEqual(res_teams.json()["teams"], [{"id": self.team_a.id, "name": "Tier 1"}])

        res_agents = self.client.get(
            reverse("get_team_agents"),
            {"department_id": self.dept_a.id, "team_id": self.team_a.id},
        )
        self.assertEqual(res_agents.status_code, 200)
        self.assertEqual(
            res_agents.json()["agents"],
            [{"user_id__id": self.agent_a.id, "user_id__first_name": "Agent", "user_id__last_name": "Alpha"}],
        )

    def test_ajax_endpoints_block_cross_company_and_unauthorized_roles(self):
        self.client.force_login(self.manager_a)
        cross_teams = self.client.get(reverse("get_department_teams"), {"department_id": self.dept_b.id})
        self.assertEqual(cross_teams.status_code, 200)
        self.assertEqual(cross_teams.json()["teams"], [])

        self.client.force_login(self.customer_a)
        forbidden = self.client.get(reverse("get_department_teams"), {"department_id": self.dept_a.id})
        self.assertEqual(forbidden.status_code, 403)

    def test_ticket_view_enforces_object_and_company_permissions(self):
        self.client.force_login(self.customer_a)
        self.assertEqual(self.client.get(reverse("view_ticket", args=[self.ticket_a.id])).status_code, 200)

        self.client.force_login(self.customer_b)
        self.assertEqual(self.client.get(reverse("view_ticket", args=[self.ticket_a.id])).status_code, 403)

        self.client.force_login(self.other_agent_a)
        self.assertEqual(self.client.get(reverse("view_ticket", args=[self.ticket_a.id])).status_code, 403)

        self.client.force_login(self.agent_a)
        self.assertEqual(self.client.get(reverse("view_ticket", args=[self.ticket_a.id])).status_code, 200)

    def test_create_ticket_accepts_uppercase_extension_and_saves_attachment(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                self.client.force_login(self.manager_a)
                upload = SimpleUploadedFile("SCREENSHOT.PNG", b"png-bytes", content_type="image/png")
                res = self.client.post(
                    reverse("create_tickets"),
                    {
                        "customer": str(self.customer_a.id),
                        "category": str(self.cat_a.id),
                        "subject": "Printer offline",
                        "description": "Office printer unresponsive",
                        "priority": Ticket.Priority.MEDIUM,
                        "filename": "printer",
                        "file": upload,
                    },
                )
                self.assertEqual(res.status_code, 302)
                created = Ticket.objects.get(subject="Printer offline")
                attachment = TicketAttachment.objects.get(ticket=created)
                self.assertEqual(attachment.uploaded_by, self.manager_a)

                self.client.force_login(self.customer_b)
                self.assertEqual(
                    self.client.get(reverse("download_attachment", args=[attachment.id])).status_code,
                    403,
                )

    def test_ticket_comment_only_allows_assigned_agent(self):
        url = reverse("ticket_comment", args=[self.ticket_a.id])

        self.client.force_login(self.other_agent_a)
        res_forbidden = self.client.post(url, {"status": Ticket.Status.IN_PROGRESS, "comment": "Unauthorized"})
        self.assertEqual(res_forbidden.status_code, 403)

        self.client.force_login(self.agent_a)
        res_ok = self.client.post(url, {"status": Ticket.Status.IN_PROGRESS, "comment": "Investigating VPN"})
        self.assertEqual(res_ok.status_code, 302)
        self.ticket_a.refresh_from_db()
        self.assertEqual(self.ticket_a.status, Ticket.Status.IN_PROGRESS)
        self.assertEqual(TicketComment.objects.filter(ticket=self.ticket_a, user=self.agent_a).count(), 1)

    def test_upload_validation_blocks_oversized_or_unsafe_files_and_sanitizes_download(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(MEDIA_ROOT=tmpdir):
                self.client.force_login(self.manager_a)

                bad_ext = SimpleUploadedFile("payload.html", b"<script>alert(1)</script>", content_type="text/html")
                res_bad = self.client.post(
                    reverse("create_tickets"),
                    {
                        "customer": str(self.customer_a.id),
                        "category": str(self.cat_a.id),
                        "subject": "Bad file",
                        "description": "Should fail",
                        "priority": Ticket.Priority.LOW,
                        "filename": "payload",
                        "file": bad_ext,
                    },
                )
                self.assertEqual(res_bad.status_code, 200)
                self.assertFalse(Ticket.objects.filter(subject="Bad file").exists())

                oversized = SimpleUploadedFile("big.png", b"a" * (5 * 1024 * 1024 + 1), content_type="image/png")
                res_big = self.client.post(
                    reverse("create_tickets"),
                    {
                        "customer": str(self.customer_a.id),
                        "category": str(self.cat_a.id),
                        "subject": "Too big",
                        "description": "Should fail",
                        "priority": Ticket.Priority.LOW,
                        "filename": "big",
                        "file": oversized,
                    },
                )
                self.assertEqual(res_big.status_code, 200)
                self.assertFalse(Ticket.objects.filter(subject="Too big").exists())

                valid = SimpleUploadedFile("ok.png", b"png-data", content_type="image/png")
                res_ok = self.client.post(
                    reverse("create_tickets"),
                    {
                        "customer": str(self.customer_a.id),
                        "category": str(self.cat_a.id),
                        "subject": "Clean attachment",
                        "description": "Valid upload",
                        "priority": Ticket.Priority.MEDIUM,
                        "filename": "../../evil/name",
                        "file": valid,
                    },
                )
                self.assertEqual(res_ok.status_code, 302)
                att = TicketAttachment.objects.get(ticket__subject="Clean attachment")
                dl = self.client.get(reverse("download_attachment", args=[att.id]) + "?inline=1")
                try:
                    self.assertEqual(dl.status_code, 200)
                    self.assertEqual(dl.headers.get("X-Content-Type-Options"), "nosniff")
                    self.assertNotIn("..", dl.headers.get("Content-Disposition", ""))
                finally:
                    dl.close()

    def test_realtime_notifications_lifecycle_and_recipient_isolation(self):
        self.client.force_login(self.customer_a)
        res_create = self.client.post(
            reverse("create_tickets"),
            {
                "customer": str(self.customer_a.id),
                "category": str(self.cat_a.id),
                "subject": "Email sync error",
                "description": "Outlook fails to sync",
                "priority": Ticket.Priority.HIGH,
                "filename": "",
            },
        )
        self.assertEqual(res_create.status_code, 302)
        new_ticket = Ticket.objects.get(subject="Email sync error")

        # Admin & Manager receive notification; customer (the actor) does not
        self.client.force_login(self.manager_a)
        feed = self.client.get(reverse("notifications_feed"))
        self.assertEqual(feed.status_code, 200)
        data = feed.json()
        self.assertEqual(data["unread_count"], 1)
        notif_id = data["notifications"][0]["id"]
        self.assertIn(new_ticket.ticket_number, data["notifications"][0]["title"])

        # Customer B cannot mark Manager A's notification read
        self.client.force_login(self.customer_b)
        self.assertEqual(
            self.client.post(reverse("mark_notification_read", args=[notif_id])).status_code,
            404,
        )

        # Assigning ticket notifies assigned agent
        self.client.force_login(self.manager_a)
        res_assign = self.client.post(
            reverse("assign_to_agents", args=[new_ticket.id]),
            {
                "department": str(self.dept_a.id),
                "team": str(self.team_a.id),
                "agent": str(self.agent_a.id),
                "priority": Ticket.Priority.URGENT,
            },
        )
        self.assertEqual(res_assign.status_code, 302)

        self.client.force_login(self.agent_a)
        agent_feed = self.client.get(reverse("notifications_feed")).json()
        self.assertEqual(agent_feed["unread_count"], 1)

        # Mark all read for agent
        self.assertEqual(self.client.post(reverse("mark_all_notifications_read")).status_code, 200)
        self.assertEqual(self.client.get(reverse("notifications_feed")).json()["unread_count"], 0)
        self.assertEqual(Notification.objects.filter(recipient=self.agent_a, is_read=False).count(), 0)

    def test_run_notifier_command_dispatches_os_alerts_for_unread_notifications(self):
        Notification.objects.create(
            recipient=self.manager_a,
            ticket=self.ticket_a,
            title="New Ticket TKT-Alpha Corp-1",
            message="VPN disconnected",
            kind=Notification.Kind.CREATED,
        )
        with patch("tickets.management.commands.run_notifier.send_desktop_notification") as mock_send:
            call_command("run_notifier", email=self.manager_a.email, once=True)
            mock_send.assert_called_once_with("New Ticket TKT-Alpha Corp-1", "VPN disconnected")

    def test_admin_customer_and_employee_access_points_and_flow(self):
        # 1. Customer: dashboard, own queue, ticket creation -> view_ticket, blocked from admin/agent actions
        self.client.force_login(self.customer_a)
        cust_dash = self.client.get(reverse("dashboard"))
        self.assertEqual(cust_dash.status_code, 200)
        self.assertContains(cust_dash, "My Tickets")
        self.assertContains(cust_dash, reverse("create_tickets"))

        cust_queue = self.client.get(reverse("view_assigned_tickets"))
        self.assertEqual(cust_queue.status_code, 200)
        self.assertContains(cust_queue, self.ticket_a.ticket_number)

        res_cust_create = self.client.post(
            reverse("create_tickets"),
            {
                "customer": str(self.customer_a.id),
                "category": str(self.cat_a.id),
                "subject": "Keyboard replacement",
                "description": "Spacebar sticking",
                "priority": Ticket.Priority.MEDIUM,
                "filename": "",
            },
        )
        cust_ticket = Ticket.objects.get(subject="Keyboard replacement")
        self.assertRedirects(res_cust_create, reverse("view_ticket", args=[cust_ticket.id]))
        self.assertEqual(self.client.get(reverse("home")).status_code, 403)
        self.assertEqual(self.client.get(reverse("assign_to_agents", args=[cust_ticket.id])).status_code, 403)
        self.assertEqual(self.client.get(reverse("ticket_comment", args=[cust_ticket.id])).status_code, 403)
        self.assertEqual(self.client.get(reverse("view_ticket_categories", args=[self.company_a.id])).status_code, 403)

        # 2. Employee (Agent): dashboard, categories, assigned tickets, update without changing status, blocked from admin
        self.client.force_login(self.agent_a)
        agent_dash = self.client.get(reverse("dashboard"))
        self.assertEqual(agent_dash.status_code, 200)
        self.assertContains(agent_dash, "Assigned Tickets")
        self.assertContains(agent_dash, reverse("view_ticket_categories", args=[self.company_a.id]))

        self.assertEqual(self.client.get(reverse("home")).status_code, 403)
        self.assertEqual(self.client.get(reverse("sign_up")).status_code, 403)
        self.assertEqual(self.client.get(reverse("assign_to_agents", args=[self.ticket_a.id])).status_code, 403)
        self.assertEqual(self.client.get(reverse("view_ticket_categories", args=[self.company_a.id])).status_code, 200)
        self.assertEqual(self.client.get(reverse("add_ticket_category", args=[self.company_a.id])).status_code, 403)

        # Agent raises ticket on behalf of customer -> redirects cleanly to assigned queue (not 403)
        res_agent_create = self.client.post(
            reverse("create_tickets"),
            {
                "customer": str(self.customer_a.id),
                "category": str(self.cat_a.id),
                "subject": "Monitor flicker",
                "description": "DisplayPort cable loose",
                "priority": Ticket.Priority.LOW,
                "filename": "",
            },
        )
        self.assertRedirects(res_agent_create, reverse("view_assigned_tickets"))

        # Agent can view and update assigned ticket while keeping existing status
        self.assertEqual(self.client.get(reverse("ticket_comment", args=[self.ticket_a.id])).status_code, 200)
        res_comment = self.client.post(
            reverse("ticket_comment", args=[self.ticket_a.id]),
            {"status": self.ticket_a.status, "comment": "Checked VPN gateway logs"},
        )
        self.assertRedirects(res_comment, reverse("view_assigned_tickets"))

        # 3. Company Admin: full org, team, category, user, queue, and assignment access; blocked from super-admin company add & agent comment
        self.client.force_login(self.admin_a)
        admin_dash = self.client.get(reverse("dashboard"))
        self.assertEqual(admin_dash.status_code, 200)
        self.assertContains(admin_dash, reverse("home"))
        self.assertContains(admin_dash, reverse("sign_up"))

        self.assertEqual(self.client.get(reverse("home")).status_code, 200)
        self.assertEqual(self.client.get(reverse("add_view_teams", args=[self.company_a.id])).status_code, 200)
        self.assertEqual(self.client.get(reverse("view_ticket_categories", args=[self.company_a.id])).status_code, 200)
        self.assertEqual(self.client.get(reverse("sign_up")).status_code, 200)
        self.assertEqual(self.client.get(reverse("assign_to_agents", args=[cust_ticket.id])).status_code, 200)
        self.assertEqual(self.client.get(reverse("view_ticket", args=[cust_ticket.id])).status_code, 200)
        self.assertEqual(self.client.get(reverse("ticket_comment", args=[cust_ticket.id])).status_code, 403)
        self.assertEqual(self.client.get(reverse("add_company")).status_code, 403)

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_NOTIFICATIONS_ENABLED=True,
    )
    def test_email_notifications_and_ticket_escalation_management(self):
        mail.outbox.clear()
        self.client.force_login(self.customer_a)

        # Raise a low-priority ticket -> should email managers/admins
        res_create = self.client.post(
            reverse("create_tickets"),
            {
                "customer": str(self.customer_a.id),
                "category": str(self.cat_a.id),
                "subject": "Payroll app down",
                "description": "Unable to submit payroll",
                "priority": Ticket.Priority.LOW,
                "filename": "",
            },
        )
        self.assertEqual(res_create.status_code, 302)
        tkt = Ticket.objects.get(subject="Payroll app down")
        self.assertTrue(len(mail.outbox) >= 1)
        self.assertIn(tkt.ticket_number, mail.outbox[0].subject)

        # Customer escalates Level 2 -> sets is_escalated, bumps priority to URGENT, notifies & emails staff
        mail.outbox.clear()
        esc_url = reverse("escalate_ticket", args=[tkt.id])
        self.assertEqual(self.client.get(esc_url).status_code, 200)
        res_esc = self.client.post(
            esc_url,
            {"level": "2", "reason": "Month-end payroll deadline in 1 hour"},
        )
        self.assertRedirects(res_esc, reverse("view_ticket", args=[tkt.id]))
        tkt.refresh_from_db()
        self.assertTrue(tkt.is_escalated)
        self.assertEqual(tkt.escalation_level, 2)
        self.assertEqual(tkt.priority, Ticket.Priority.URGENT)
        self.assertEqual(tkt.escalated_by, self.customer_a)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.manager_a, ticket=tkt, kind=Notification.Kind.ESCALATED
            ).exists()
        )
        self.assertTrue(any("Escalated" in m.subject for m in mail.outbox))

        # Cross-company customer blocked from escalating
        self.client.force_login(self.customer_b)
        self.assertEqual(self.client.post(esc_url, {"level": "1", "reason": "Bypass"}).status_code, 403)

    def test_analytics_reporting_csv_export_and_dashboard_insights(self):
        # Flag one escalated ticket with formula prefix to verify CSV neutralization
        formula_ticket = Ticket.objects.create(
            ticket_number="TKT-Alpha Corp-2",
            company_id=self.company_a,
            customer_id=self.customer_a,
            category_id=self.cat_a,
            subject="=CMD|calc",
            description="Formula test",
            priority=Ticket.Priority.URGENT,
            is_escalated=True,
            escalation_level=2,
        )

        # Customer blocked from org analytics & CSV export
        self.client.force_login(self.customer_a)
        self.assertEqual(self.client.get(reverse("analytics_report")).status_code, 403)
        self.assertEqual(self.client.get(reverse("export_analytics_csv")).status_code, 403)

        # Customer still sees dashboard insights card
        cust_dash = self.client.get(reverse("dashboard"))
        self.assertContains(cust_dash, "Workspace Insights")
        self.assertContains(cust_dash, "Resolution Rate")

        # Manager sees Analytics page & CSV export
        self.client.force_login(self.manager_a)
        res_analytics = self.client.get(reverse("analytics_report") + "?days=30")
        self.assertEqual(res_analytics.status_code, 200)
        self.assertContains(res_analytics, "Resolution Rate")
        self.assertContains(res_analytics, formula_ticket.ticket_number)

        res_csv = self.client.get(reverse("export_analytics_csv"))
        self.assertEqual(res_csv.status_code, 200)
        self.assertEqual(res_csv.headers.get("Content-Type"), "text/csv")
        csv_text = res_csv.content.decode("utf-8")
        self.assertIn("'=CMD|calc", csv_text)
