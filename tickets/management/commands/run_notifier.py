import platform
import subprocess
import time
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from tickets.models import Notification


def send_desktop_notification(title, message):
    """Dispatches a native OS notification without external dependencies."""
    system = platform.system()
    safe_title = (title or "ServiceDesk").replace('"', "'")[:120]
    safe_msg = (message or "").replace('"', "'")[:220]

    if system == "Windows":
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "Add-Type -AssemblyName System.Drawing; "
            "$n = New-Object System.Windows.Forms.NotifyIcon; "
            "$n.Icon = [System.Drawing.SystemIcons]::Information; "
            "$n.BalloonTipTitle = $env:SD_TITLE; "
            "$n.BalloonTipText = $env:SD_MSG; "
            "$n.Visible = $true; "
            "$n.ShowBalloonTip(5000); "
            "Start-Sleep -Seconds 5; "
            "$n.Dispose()"
        )
        import os

        env = os.environ.copy()
        env["SD_TITLE"] = title or "ServiceDesk"
        env["SD_MSG"] = message or ""
        subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
            env=env,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    elif system == "Darwin":
        subprocess.run(
            ["osascript", "-e", f'display notification "{safe_msg}" with title "{safe_title}"'],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        subprocess.run(
            ["notify-send", title or "ServiceDesk", message or ""],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


class Command(BaseCommand):
    help = "Poll unread ServiceDesk notifications and fire native laptop OS notifications even when the browser is closed."

    def add_arguments(self, parser):
        parser.add_argument("--email", type=str, help="Recipient user email to watch (watches all active users if omitted)")
        parser.add_argument("--interval", type=int, default=5, help="Polling interval in seconds (default: 5)")
        parser.add_argument("--once", action="store_true", help="Run one polling cycle and exit")

    def handle(self, *args, **options):
        email = options.get("email")
        interval = max(2, int(options.get("interval") or 5))
        once = bool(options.get("once"))

        recipient = None
        if email:
            recipient = User.objects.filter(email=email.strip().lower(), is_active=True).first()
            if not recipient:
                raise CommandError(f"Active user with email '{email}' not found.")
            self.stdout.write(self.style.SUCCESS(f"Watching laptop desktop notifications for {recipient.email}..."))
        else:
            self.stdout.write(self.style.SUCCESS("Watching laptop desktop notifications for all active users..."))

        seen_ids = set()

        while True:
            qs = Notification.objects.filter(is_read=False).order_by("id")
            if recipient:
                qs = qs.filter(recipient=recipient)

            for notif in qs:
                if notif.id in seen_ids:
                    continue
                seen_ids.add(notif.id)
                prefix = f"[{notif.recipient.first_name}] " if not recipient else ""
                send_desktop_notification(f"{prefix}{notif.title}", notif.message)
                self.stdout.write(f"Notified {notif.recipient.email}: {notif.title}")

            if once:
                break
            try:
                time.sleep(interval)
            except KeyboardInterrupt:
                self.stdout.write("Stopped desktop notifier.")
                break
