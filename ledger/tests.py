import json
from datetime import datetime
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Expense
from .services.categorization import match_category, parse_expense_text
from .services.telegram import process_telegram_update


class CategorizationTests(TestCase):
    def test_parse_expense_text_uses_last_number_as_amount(self):
        title, amount = parse_expense_text("такси 1 200")

        self.assertEqual(title, "такси")
        self.assertEqual(amount, Decimal("1200.00"))

    def test_default_keywords_match_food(self):
        user = User.objects.create_user("ali", password="pass12345")

        category = match_category(user, "бургер")

        self.assertEqual(category.name, "Еда")


class TelegramTests(TestCase):
    @patch("ledger.services.telegram.send_telegram_message", return_value=True)
    def test_link_and_create_expense_from_telegram(self, mocked_send):
        user = User.objects.create_user("botuser", password="pass12345")
        code = user.profile.telegram_link_code

        link_result = process_telegram_update(
            {
                "update_id": 100,
                "message": {
                    "chat": {"id": 777, "username": "botuser_tg"},
                    "text": f"/start {code}",
                },
            }
        )
        expense_result = process_telegram_update(
            {
                "update_id": 101,
                "message": {
                    "chat": {"id": 777, "username": "botuser_tg"},
                    "text": "такси 1200",
                },
            }
        )

        self.assertTrue(link_result["ok"])
        self.assertTrue(expense_result["ok"])
        expense = Expense.objects.get(owner=user)
        self.assertEqual(expense.amount, Decimal("1200.00"))
        self.assertEqual(expense.category.name, "Проезд")

    @override_settings(TELEGRAM_WEBHOOK_SECRET="secret")
    def test_webhook_rejects_wrong_secret(self):
        response = self.client.post(
            reverse("telegram_webhook"),
            data=json.dumps({}),
            content_type="application/json",
            HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="wrong",
        )

        self.assertEqual(response.status_code, 403)


class ExpenseActionTests(TestCase):
    def test_quick_update_changes_amount_and_time(self):
        user = User.objects.create_user("webuser", password="pass12345")
        expense = Expense.objects.create(
            owner=user,
            title="Кофе",
            amount=Decimal("900.00"),
            spent_at=timezone.make_aware(datetime(2026, 7, 3, 9, 0)),
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse("expense_quick_update", args=[expense.pk]),
            {
                "amount": "1250.50",
                "spent_at": "2026-07-03T18:45",
                "next": reverse("dashboard"),
            },
        )

        self.assertRedirects(response, reverse("dashboard"))
        expense.refresh_from_db()
        self.assertEqual(expense.amount, Decimal("1250.50"))
        spent_at = timezone.localtime(expense.spent_at)
        self.assertEqual(spent_at.hour, 18)
        self.assertEqual(spent_at.minute, 45)
