import json
import logging
from urllib import request
from urllib.parse import urlencode

from django.conf import settings
from django.db import IntegrityError

from ledger.models import Expense, TelegramUpdate, UserProfile
from ledger.services.categorization import create_expense_from_text

logger = logging.getLogger(__name__)


def get_bot_username():
    if settings.TELEGRAM_BOT_USERNAME:
        return settings.TELEGRAM_BOT_USERNAME

    if not settings.TELEGRAM_BOT_TOKEN:
        return ""

    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/getMe"
    try:
        with request.urlopen(url, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        logger.exception("Failed to resolve Telegram bot username")
        return ""

    if not payload.get("ok"):
        return ""

    return (payload.get("result") or {}).get("username", "")


def send_telegram_message(chat_id, text):
    if not settings.TELEGRAM_BOT_TOKEN:
        return False

    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
    body = urlencode({"chat_id": chat_id, "text": text}).encode("utf-8")
    try:
        with request.urlopen(url, data=body, timeout=10) as response:
            return 200 <= response.status < 300
    except Exception:
        logger.exception("Failed to send Telegram message")
        return False


def extract_message(payload):
    return payload.get("message") or payload.get("edited_message") or {}


def _remember_update(payload):
    update_id = payload.get("update_id")
    if update_id is None:
        return True
    try:
        TelegramUpdate.objects.create(update_id=update_id, payload=payload)
        return True
    except IntegrityError:
        return False


def _link_chat(chat_id, username, code):
    try:
        profile = UserProfile.objects.select_related("user").get(telegram_link_code=code)
    except UserProfile.DoesNotExist:
        return "Код не найден. Откройте профиль на сайте и скопируйте свежий код."

    already_linked = UserProfile.objects.filter(telegram_chat_id=chat_id).exclude(
        pk=profile.pk
    )
    if already_linked.exists():
        return "Этот Telegram уже привязан к другому аккаунту."

    profile.telegram_chat_id = chat_id
    profile.telegram_username = username or ""
    profile.save(update_fields=["telegram_chat_id", "telegram_username"])
    return f"Готово, Telegram привязан к аккаунту {profile.user.username}."


def process_telegram_update(payload):
    if not _remember_update(payload):
        return {"ok": True, "duplicate": True}

    message = extract_message(payload)
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    username = chat.get("username") or message.get("from", {}).get("username", "")
    text = (message.get("text") or "").strip()

    if not chat_id or not text:
        return {"ok": True, "ignored": True}

    lower_text = text.lower()
    if lower_text.startswith("/start") or lower_text.startswith("/link"):
        parts = text.split(maxsplit=1)
        if len(parts) == 1:
            answer = (
                "Сначала войдите на сайт, откройте профиль и отправьте сюда команду "
                "/start ВАШ_КОД."
            )
        else:
            answer = _link_chat(chat_id, username, parts[1].strip())
        send_telegram_message(chat_id, answer)
        return {"ok": True, "message": answer}

    try:
        profile = UserProfile.objects.select_related("user").get(telegram_chat_id=chat_id)
    except UserProfile.DoesNotExist:
        answer = "Telegram не привязан. Откройте профиль на сайте и отправьте /start с кодом."
        send_telegram_message(chat_id, answer)
        return {"ok": False, "error": "not_linked"}

    if not profile.is_subscription_active:
        answer = "Аккаунт не активен. Позже здесь можно будет включить оплату через Kaspi."
        send_telegram_message(chat_id, answer)
        return {"ok": False, "error": "inactive_subscription"}

    try:
        expense = create_expense_from_text(
            profile.user, text, source=Expense.Source.TELEGRAM
        )
    except ValueError as exc:
        send_telegram_message(chat_id, str(exc))
        return {"ok": False, "error": str(exc)}

    category = expense.category.name if expense.category else "Без категории"
    answer = f"Сохранил: {expense.title} - {expense.amount} тг, категория {category}."
    send_telegram_message(chat_id, answer)
    return {
        "ok": True,
        "expense_id": expense.id,
        "title": expense.title,
        "amount": str(expense.amount),
        "category": category,
    }


def get_updates(offset=None, timeout=25):
    if not settings.TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is empty")

    params = {"timeout": timeout}
    if offset:
        params["offset"] = offset

    url = (
        f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/getUpdates?"
        f"{urlencode(params)}"
    )
    with request.urlopen(url, timeout=timeout + 5) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload.get("result", [])
