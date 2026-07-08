import logging
import os
import sys
import threading

from django.conf import settings
from django.apps import AppConfig

logger = logging.getLogger(__name__)

_telegram_polling_lock = threading.Lock()
_telegram_polling_thread = None


def _is_runserver_worker():
    if len(sys.argv) < 2 or sys.argv[1] != "runserver":
        return False

    return os.environ.get("RUN_MAIN") == "true" or "--noreload" in sys.argv


class LedgerConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'ledger'

    def ready(self):
        if not getattr(settings, "TELEGRAM_AUTO_POLL", False):
            return
        if not settings.DEBUG:
            return
        if not settings.TELEGRAM_BOT_TOKEN:
            return
        if not _is_runserver_worker():
            return

        self._start_telegram_polling()

    def _start_telegram_polling(self):
        global _telegram_polling_thread

        with _telegram_polling_lock:
            if _telegram_polling_thread and _telegram_polling_thread.is_alive():
                return

            from ledger.services.telegram_polling import run_polling

            def _target():
                print("Telegram polling auto-started with runserver.")
                logger.info("Telegram polling auto-started with runserver.")
                try:
                    run_polling()
                except Exception:
                    logger.exception("Telegram polling stopped unexpectedly")

            _telegram_polling_thread = threading.Thread(
                target=_target,
                name="telegram-polling",
                daemon=True,
            )
            _telegram_polling_thread.start()
