import re
from decimal import Decimal, InvalidOperation

from django.db import transaction

from ledger.models import Category, Expense


DEFAULT_CATEGORIES = [
    {
        "name": "Еда",
        "color": "#16a34a",
        "keywords": "еда, продукты, бургер, плов, кафе, ресторан, кофе, чай, обед, ужин, завтрак, донер, пицца",
    },
    {
        "name": "Дом",
        "color": "#2563eb",
        "keywords": "дом, аренда, квартплата, коммуналка, свет, вода, интернет, мебель, ремонт",
    },
    {
        "name": "Проезд",
        "color": "#0f766e",
        "keywords": "такси, автобус, метро, проезд, бензин, топливо, дорога, поезд, билет",
    },
    {
        "name": "Развлечения",
        "color": "#0891b2",
        "keywords": "кино, игра, игры, концерт, парк, клуб, подписка, netflix, steam",
    },
    {
        "name": "Другое",
        "color": "#64748b",
        "keywords": "прочее, другое",
    },
]

AMOUNT_RE = re.compile(r"(?<!\w)(\d[\d\s]*(?:[,.]\d{1,2})?)(?!\w)")


def normalize_text(value):
    value = (value or "").lower().replace("ё", "е")
    value = re.sub(r"[^0-9a-zа-я\s]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def ensure_default_categories(user):
    for item in DEFAULT_CATEGORIES:
        Category.objects.get_or_create(
            owner=user,
            name=item["name"],
            defaults={
                "color": item["color"],
                "keywords": item["keywords"],
                "is_default": True,
            },
        )


def match_category(user, title):
    ensure_default_categories(user)
    normalized = normalize_text(title)
    fallback = None

    for category in user.categories.all():
        category_name = normalize_text(category.name)
        keywords = [normalize_text(word) for word in category.keyword_list()]
        keywords.append(category_name)

        if category.name == "Другое":
            fallback = category

        if any(keyword and keyword in normalized for keyword in keywords):
            return category

    return fallback or user.categories.first()


def parse_expense_text(text):
    text = (text or "").strip()
    if not text:
        raise ValueError("Напишите расход в формате: такси 1200")

    matches = list(AMOUNT_RE.finditer(text))
    if not matches:
        raise ValueError("Не нашёл сумму. Пример: такси 1200")

    amount_match = matches[-1]
    raw_amount = amount_match.group(1).replace(" ", "").replace(",", ".")
    try:
        amount = Decimal(raw_amount).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Сумма выглядит неверно.") from exc

    if amount <= 0:
        raise ValueError("Сумма должна быть больше нуля.")

    title = f"{text[:amount_match.start()]} {text[amount_match.end():]}"
    title = re.sub(r"[-:;,]+", " ", title)
    title = re.sub(r"\s+", " ", title).strip() or "Расход"

    return title, amount


@transaction.atomic
def create_expense_from_text(user, text, source=Expense.Source.TELEGRAM):
    title, amount = parse_expense_text(text)
    category = match_category(user, title)
    return Expense.objects.create(
        owner=user,
        title=title,
        amount=amount,
        category=category,
        source=source,
        raw_text=text,
    )
