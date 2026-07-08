from django.contrib import admin

from .models import Category, Expense, Goal, Income, TelegramUpdate, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "telegram_chat_id",
        "telegram_username",
        "monthly_salary",
        "monthly_budget_limit",
        "is_subscription_active",
        "subscription_expires_at",
        "created_at",
    )
    list_filter = ("is_subscription_active", "created_at")
    search_fields = ("user__username", "user__email", "telegram_username")
    readonly_fields = ("telegram_link_code", "created_at")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "is_default", "color", "created_at")
    list_filter = ("is_default", "created_at")
    search_fields = ("name", "keywords", "owner__username")


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "category", "amount", "spent_at", "source")
    list_filter = ("source", "category", "spent_at")
    search_fields = ("title", "raw_text", "owner__username", "owner__email")
    date_hierarchy = "spent_at"
    readonly_fields = ("created_at", "updated_at")


@admin.register(Income)
class IncomeAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "amount", "received_at")
    list_filter = ("received_at",)
    search_fields = ("title", "owner__username", "owner__email")
    date_hierarchy = "received_at"
    readonly_fields = ("created_at", "updated_at")


@admin.register(Goal)
class GoalAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "target_amount", "saved_amount", "deadline")
    list_filter = ("deadline", "created_at")
    search_fields = ("name", "owner__username", "owner__email")
    readonly_fields = ("created_at", "updated_at")


@admin.register(TelegramUpdate)
class TelegramUpdateAdmin(admin.ModelAdmin):
    list_display = ("update_id", "processed_at")
    search_fields = ("update_id",)
    readonly_fields = ("update_id", "payload", "processed_at")
