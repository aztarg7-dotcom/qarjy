from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("register/", views.register, name="register"),
    path("transactions/", views.transactions, name="transactions"),
    path("budgets/", views.budgets, name="budgets"),
    path("goals/", views.goals, name="goals"),
    path("reports/", views.reports, name="reports"),
    path("settings/", views.settings_page, name="settings_page"),
    path("quick-add/", views.quick_add_expense, name="quick_add_expense"),
    path("salary/update/", views.salary_update, name="salary_update"),
    path("telegram/open/", views.open_telegram_bot, name="open_telegram_bot"),
    path("expenses/new/", views.expense_create, name="expense_create"),
    path("expenses/<int:pk>/quick-update/", views.expense_quick_update, name="expense_quick_update"),
    path("expenses/<int:pk>/delete/", views.expense_delete, name="expense_delete"),
    path("incomes/new/", views.income_create, name="income_create"),
    path("incomes/<int:pk>/delete/", views.income_delete, name="income_delete"),
    path("goals/new/", views.goal_create, name="goal_create"),
    path("goals/<int:pk>/edit/", views.goal_update, name="goal_update"),
    path("goals/<int:pk>/delete/", views.goal_delete, name="goal_delete"),
    path("categories/", views.category_list, name="category_list"),
    path("categories/new/", views.category_create, name="category_create"),
    path("categories/<int:pk>/edit/", views.category_update, name="category_update"),
    path("categories/<int:pk>/delete/", views.category_delete, name="category_delete"),
    path("profile/", views.profile, name="profile"),
    path("staff/overview/", views.staff_overview, name="staff_overview"),
    path("api/expenses/", views.internal_expense_api, name="internal_expense_api"),
    path("api/telegram/", views.telegram_webhook, name="telegram_webhook"),
    path(
        "api/telegram/<str:secret>/",
        views.telegram_webhook,
        name="telegram_webhook_legacy",
    ),
]
