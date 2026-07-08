from django.core.management.base import BaseCommand, CommandError

from ledger.services.telegram_polling import run_polling


class Command(BaseCommand):
    help = "Run Telegram bot in long-polling mode for local development."

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS("Telegram polling started. Press Ctrl+C to stop."))

        try:
            run_polling()
        except RuntimeError as exc:
            raise CommandError(str(exc)) from exc
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING("Telegram polling stopped."))
