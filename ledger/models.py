import uuid
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


def generate_link_code():
    return uuid.uuid4().hex[:16]


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    telegram_chat_id = models.BigIntegerField(blank=True, null=True, unique=True)
    telegram_username = models.CharField(max_length=128, blank=True)
    telegram_link_code = models.CharField(
        max_length=32, unique=True, default=generate_link_code
    )
    monthly_salary = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    monthly_budget_limit = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    is_subscription_active = models.BooleanField(default=True)
    subscription_expires_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def regenerate_link_code(self):
        self.telegram_link_code = generate_link_code()
        self.save(update_fields=["telegram_link_code"])

    def __str__(self):
        return f"Профиль {self.user.username}"


class Category(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=80)
    color = models.CharField(max_length=16, default="#2563eb")
    keywords = models.TextField(
        blank=True,
        help_text="Слова через запятую: бургер, плов, такси",
    )
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "name"], name="unique_category_name_per_user"
            )
        ]

    def keyword_list(self):
        return [item.strip().lower() for item in self.keywords.split(",") if item.strip()]

    def __str__(self):
        return self.name


class Expense(models.Model):
    class Source(models.TextChoices):
        WEB = "web", "Сайт"
        TELEGRAM = "telegram", "Telegram"
        API = "api", "API"

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="expenses")
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        related_name="expenses",
        blank=True,
        null=True,
    )
    title = models.CharField(max_length=160)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    spent_at = models.DateTimeField(default=timezone.now)
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.WEB)
    raw_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-spent_at", "-created_at"]
        indexes = [
            models.Index(fields=["owner", "spent_at"]),
            models.Index(fields=["owner", "category"]),
        ]

    def __str__(self):
        return f"{self.title} - {self.amount}"


class Income(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="incomes")
    title = models.CharField(max_length=160)
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    received_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-received_at", "-created_at"]
        indexes = [
            models.Index(fields=["owner", "received_at"]),
        ]

    def __str__(self):
        return f"{self.title} + {self.amount}"


class Goal(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="goals")
    name = models.CharField(max_length=120)
    target_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    saved_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    deadline = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["deadline", "-created_at"]
        indexes = [
            models.Index(fields=["owner", "deadline"]),
        ]

    @property
    def progress_percent(self):
        if not self.target_amount:
            return 0
        progress = self.saved_amount / self.target_amount * Decimal("100")
        return min(int(progress.quantize(Decimal("1"))), 100)

    def __str__(self):
        return self.name


class TelegramUpdate(models.Model):
    update_id = models.BigIntegerField(unique=True)
    payload = models.JSONField(default=dict)
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-processed_at"]

    def __str__(self):
        return str(self.update_id)


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if not created:
        return

    UserProfile.objects.create(user=instance)

    from ledger.services.categorization import ensure_default_categories

    ensure_default_categories(instance)
