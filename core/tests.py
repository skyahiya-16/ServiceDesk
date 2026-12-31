from django.test import TestCase
from django.urls import reverse


class CoreEndpointsTestCase(TestCase):
    def test_health_check_returns_ok_json(self):
        res = self.client.get(reverse("health_check"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"status": "ok"})

    def test_service_worker_and_manifest_serve_successfully(self):
        sw = self.client.get(reverse("service_worker"))
        try:
            self.assertEqual(sw.status_code, 200)
            self.assertEqual(sw.headers.get("Service-Worker-Allowed"), "/")
        finally:
            sw.close()

        manifest = self.client.get(reverse("web_manifest"))
        try:
            self.assertEqual(manifest.status_code, 200)
            self.assertIn("ServiceDesk", b"".join(manifest.streaming_content).decode("utf-8"))
        finally:
            manifest.close()
