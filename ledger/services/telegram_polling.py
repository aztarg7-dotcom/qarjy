import logging
from time import sleep

from django.conf import settings

from ledger.services.telegram import get_updates, process_telegram_update

logger = logging.getLogger(__name__)


def _wait(stop_event, seconds):
    if stop_event is None:
        sleep(seconds)
        return
    stop_event.wait(seconds)


def run_polling(stop_event=None, idle_sleep=1, error_sleep=5):
    if not settings.TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is empty")

    offset = None

    while not (stop_event and stop_event.is_set()):
        try:
            updates = get_updates(offset=offset)
        except RuntimeError:
            raise
        except Exception:
            logger.exception("Telegram polling request failed")
            _wait(stop_event, error_sleep)
            continue

        for update in updates:
            update_id = update.get("update_id")
            try:
                process_telegram_update(update)
            except Exception:
                logger.exception("Failed to process Telegram update")
            finally:
                if update_id is not None:
                    next_offset = update_id + 1
                    if offset is None or next_offset > offset:
                        offset = next_offset

        if not updates:
            _wait(stop_event, idle_sleep)
