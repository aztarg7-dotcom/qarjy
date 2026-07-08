import json
from urllib import request
from urllib.parse import urlencode

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Register Telegram webhook URL."

    def add_arguments(self, parser):
        parser.add_argument(
            "base_url", help="Public HTTPS base URL, for example https://example.com"
        )

    def handle(self, *args, **options):
        if not settings.TELEGRAM_BOT_TOKEN:
            raise CommandError("TELEGRAM_BOT_TOKEN is empty")
        if not settings.TELEGRAM_WEBHOOK_SECRET:
            raise CommandError("TELEGRAM_WEBHOOK_SECRET is empty")

        base_url = options["base_url"].rstrip("/")
        webhook_url = f"{base_url}/api/telegram/"
        telegram_url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/setWebhook"
        body = urlencode(
            {
                "url": webhook_url,
                "secret_token": settings.TELEGRAM_WEBHOOK_SECRET,
            }
        ).encode("utf-8")

        with request.urlopen(telegram_url, data=body, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))

        if not payload.get("ok"):
            raise CommandError(payload)

        self.stdout.write(self.style.SUCCESS(f"Webhook set: {webhook_url}"))
