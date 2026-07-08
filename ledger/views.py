import json
from datetime import datetime, time, timedelta
from decimal import Decimal
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .forms import (
    BudgetLimitForm,
    CategoryForm,
    ExpenseForm,
    ExpenseQuickUpdateForm,
    GoalForm,
    IncomeForm,
    RegistrationForm,
    SalaryForm,
)
from .models import Category, Expense, Goal, Income
from .services.categorization import (
    create_expense_from_text,
    ensure_default_categories,
    match_category,
)
from .services.telegram import get_bot_username, process_telegram_update

MONTH_NAMES = (
    "",
    "Январь",
    "Февраль",
    "Март",
    "Апрель",
    "Май",
    "Июнь",
    "Июль",
    "Август",
    "Сентябрь",
    "Октябрь",
    "Ноябрь",
    "Декабрь",
)

CHART_LEFT = Decimal("54")
CHART_RIGHT = Decimal("552")
CHART_TOP = Decimal("10")
CHART_BOTTOM = Decimal("94")
CHART_HEIGHT = CHART_BOTTOM - CHART_TOP
CHART_WIDTH = CHART_RIGHT - CHART_LEFT


def _secret_matches(provided, expected):
    return bool(provided and expected and constant_time_compare(provided, expected))


def _redirect_back(request, fallback="dashboard"):
    next_url = request.POST.get("next") or request.GET.get("next")
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}
    ):
        return redirect(next_url)
    return redirect(fallback)


def _make_aware(day):
    return timezone.make_aware(
        datetime.combine(day, time.min), timezone.get_current_timezone()
    )


def _period_bounds(request):
    today = timezone.localdate()
    period = request.GET.get("period", "month")

    if period == "today":
        start = _make_aware(today)
        end = start + timedelta(days=1)
        label = "Сегодня"
    elif period == "year":
        start = _make_aware(today.replace(month=1, day=1))
        end = _make_aware(today.replace(year=today.year + 1, month=1, day=1))
        label = f"{today.year} год"
    elif period == "custom":
        start_raw = request.GET.get("start")
        end_raw = request.GET.get("end")
        try:
            start_day = datetime.strptime(start_raw, "%Y-%m-%d").date()
            end_day = datetime.strptime(end_raw, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            start_day = today.replace(day=1)
            end_day = today
        start = _make_aware(start_day)
        end = _make_aware(end_day + timedelta(days=1))
        label = f"{start_day:%d.%m.%Y} - {end_day:%d.%m.%Y}"
    else:
        start = _make_aware(today.replace(day=1))
        if today.month == 12:
            next_month = today.replace(year=today.year + 1, month=1, day=1)
        else:
            next_month = today.replace(month=today.month + 1, day=1)
        end = _make_aware(next_month)
        period = "month"
        label = "Этот месяц"

    return period, start, end, label


def _money_label(value):
    value = int(Decimal(value).quantize(Decimal("1")))
    if value >= 1000:
        return f"{value // 1000}k"
    return str(value)


def _axis_max(value):
    value = Decimal(value or 0)
    if value <= 0:
        return Decimal("60000")

    step = Decimal("1000")
    if value > 10000:
        step = Decimal("5000")
    if value > 50000:
        step = Decimal("10000")
    if value > 150000:
        step = Decimal("50000")

    return ((value + step - Decimal("1")) // step) * step


def _svg_number(value):
    return f"{float(value):.1f}"


def _build_chart_data(start, end, daily_rows):
    start_day = start.date()
    days_count = max((end.date() - start_day).days, 1)
    daily_totals = {item["day"]: item["total"] or Decimal("0") for item in daily_rows}

    cumulative = Decimal("0")
    values = []
    for offset in range(days_count):
        day = start_day + timedelta(days=offset)
        cumulative += daily_totals.get(day, Decimal("0"))
        values.append((day, cumulative))

    max_axis = _axis_max(max((amount for _, amount in values), default=Decimal("0")))
    points = []
    for index, (_, amount) in enumerate(values):
        if len(values) == 1:
            x = CHART_RIGHT
        else:
            x = CHART_LEFT + CHART_WIDTH * Decimal(index) / Decimal(len(values) - 1)
        y = CHART_BOTTOM - (CHART_HEIGHT * amount / max_axis)
        points.append((x, y))

    line_points = " ".join(f"{_svg_number(x)},{_svg_number(y)}" for x, y in points)
    area_points = f"{line_points} {_svg_number(CHART_RIGHT)},{_svg_number(CHART_BOTTOM)} {_svg_number(CHART_LEFT)},{_svg_number(CHART_BOTTOM)}"
    last_x, last_y = points[-1]
    path_d = _smooth_path(points)
    area_d = f"{path_d} L {_svg_number(CHART_RIGHT)} {_svg_number(CHART_BOTTOM)} L {_svg_number(CHART_LEFT)} {_svg_number(CHART_BOTTOM)} Z"

    y_ticks = []
    for index in range(6):
        value = max_axis * Decimal(index) / Decimal(5)
        y = CHART_BOTTOM - (CHART_HEIGHT * Decimal(index) / Decimal(5))
        y_ticks.append({"label": _money_label(value), "y": _svg_number(y)})

    x_ticks = []
    tick_indexes = sorted(
        {
            0,
            max(days_count // 4, 0),
            max(days_count // 2, 0),
            max((days_count * 3) // 4, 0),
            days_count - 1,
        }
    )
    for index in tick_indexes:
        day = start_day + timedelta(days=index)
        x = CHART_LEFT if days_count == 1 else CHART_LEFT + CHART_WIDTH * Decimal(index) / Decimal(days_count - 1)
        if index == 0:
            anchor = "start"
        elif index == days_count - 1:
            anchor = "end"
        else:
            anchor = "middle"
        x_ticks.append({
            "label": f"{day.day} {MONTH_NAMES[day.month][:3].lower()}.",
            "x": _svg_number(x),
            "anchor": anchor,
        })

    return {
        "area_points": area_points,
        "line_points": line_points,
        "area_d": area_d,
        "path_d": path_d,
        "last_x": _svg_number(last_x),
        "last_y": _svg_number(last_y),
        "x_ticks": x_ticks,
        "y_ticks": y_ticks,
    }


def _smooth_path(points):
    if not points:
        return ""
    first_x, first_y = points[0]
    path = [f"M {_svg_number(first_x)} {_svg_number(first_y)}"]
    path.extend(f"L {_svg_number(x)} {_svg_number(y)}" for x, y in points[1:])
    return " ".join(path)


def _build_donut_data(by_category, total):
    if not by_category or not total:
        return {
            "gradient": "#dce8f7 0% 100%",
            "segments": [],
        }

    segments = []
    gradient_parts = []
    cursor = Decimal("0")
    for item in by_category[:4]:
        amount = item["total"] or Decimal("0")
        percent = (amount / total * Decimal("100")) if total else Decimal("0")
        start = cursor
        cursor += percent
        color = item["category__color"] or "#1877f2"
        gradient_parts.append(f"{color} {float(start):.2f}% {float(cursor):.2f}%")
        segments.append(
            {
                "label": int(percent.quantize(Decimal("1"))),
                "class": f"label-{len(segments) + 1}",
            }
        )

    if cursor < Decimal("100"):
        gradient_parts.append(f"#dce8f7 {float(cursor):.2f}% 100%")

    return {
        "gradient": ", ".join(gradient_parts),
        "segments": segments,
    }


def _period_delta(start, end):
    return end - start


def _previous_period_total(user, start, end):
    delta = _period_delta(start, end)
    previous_start = start - delta
    previous_end = start
    return (
        user.expenses.filter(spent_at__gte=previous_start, spent_at__lt=previous_end)
        .aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )


def _month_count(start, end):
    start_day = start.date().replace(day=1)
    end_day = (end - timedelta(days=1)).date().replace(day=1)
    return (end_day.year - start_day.year) * 12 + end_day.month - start_day.month + 1


def _salary_for_period(profile, start, end, period):
    salary = profile.monthly_salary or Decimal("0.00")
    if salary <= 0:
        return Decimal("0.00")
    if period == "today":
        return Decimal("0.00")
    if period == "year":
        return salary * Decimal("12")
    return salary * Decimal(_month_count(start, end))


def _change_text(total, previous_total):
    if previous_total <= 0:
        return "Нет данных за прошлый период"

    diff = total - previous_total
    percent = abs(diff / previous_total * Decimal("100")).quantize(Decimal("1"))
    direction = "больше" if diff > 0 else "меньше"
    icon = "↗" if diff > 0 else "↘"
    return f"{icon} {percent}% {direction}, чем в прошлом периоде"


def _dashboard_context(request):
    ensure_default_categories(request.user)
    period, start, end, label = _period_bounds(request)
    expenses = request.user.expenses.filter(spent_at__gte=start, spent_at__lt=end)
    incomes = request.user.incomes.filter(received_at__gte=start, received_at__lt=end)

    total = expenses.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    extra_income_total = incomes.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    salary_total = _salary_for_period(request.user.profile, start, end, period)
    income_total = salary_total + extra_income_total
    by_category = list(
        expenses.values("category__name", "category__color")
        .annotate(total=Sum("amount"), count=Count("id"))
        .order_by("-total", "category__name")
    )
    for item in by_category:
        if total:
            item["percent"] = int((item["total"] / total * 100).quantize(Decimal("1")))
        else:
            item["percent"] = 0

    daily = list(
        expenses.annotate(day=TruncDate("spent_at"))
        .values("day")
        .annotate(total=Sum("amount"))
        .order_by("day")
    )
    recent_expenses = request.user.expenses.select_related("category")[:8]
    recent_incomes = request.user.incomes.all()[:5]
    period_caption = f"{MONTH_NAMES[start.date().month]} {start.date().year}"
    previous_total = _previous_period_total(request.user, start, end)

    return {
        "period": period,
        "period_label": label,
        "period_caption": period_caption,
        "start": start.date().isoformat(),
        "end": (end - timedelta(days=1)).date().isoformat(),
        "total": total,
        "income_total": income_total,
        "extra_income_total": extra_income_total,
        "salary_total": salary_total,
        "monthly_salary": request.user.profile.monthly_salary,
        "balance_total": income_total - total,
        "by_category": by_category,
        "daily": daily,
        "recent_expenses": recent_expenses,
        "recent_incomes": recent_incomes,
        "chart": _build_chart_data(start, end, daily),
        "donut": _build_donut_data(by_category, total),
        "change_text": _change_text(total, previous_total),
    }


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            ensure_default_categories(user)
            login(request, user)
            messages.success(request, "Аккаунт создан. Можно добавлять расходы.")
            return redirect("dashboard")
    else:
        form = RegistrationForm()

    return render(request, "register.html", {"form": form})


@login_required
def dashboard(request):
    return render(request, "dashboard.html", _dashboard_context(request))


@login_required
@require_POST
def salary_update(request):
    form = SalaryForm(request.POST, instance=request.user.profile)
    if form.is_valid():
        form.save()
        messages.success(request, "Зарплата обновлена.")
    else:
        messages.error(request, "Проверьте сумму зарплаты.")
    return _redirect_back(request)


@login_required
@require_POST
def quick_add_expense(request):
    text = request.POST.get("text", "")
    try:
        expense = create_expense_from_text(
            request.user, text, source=Expense.Source.TELEGRAM
        )
    except ValueError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            f"Расход «{expense.title}» на {expense.amount} тг сохранён.",
        )

    return _redirect_back(request)


@login_required
def income_create(request):
    if request.method == "POST":
        form = IncomeForm(request.POST)
        if form.is_valid():
            income = form.save(commit=False)
            income.owner = request.user
            income.save()
            messages.success(request, "Доход сохранён.")
            return redirect("dashboard")
    else:
        form = IncomeForm()

    return render(request, "income_form.html", {"form": form})


@login_required
@require_POST
def income_delete(request, pk):
    income = get_object_or_404(Income, pk=pk, owner=request.user)
    income.delete()
    messages.success(request, "Доход удалён.")
    return _redirect_back(request)


@login_required
def transactions(request):
    context = _dashboard_context(request)
    expenses = [
        {
            "kind": "expense",
            "date": expense.spent_at,
            "title": expense.title,
            "category": expense.category,
            "amount": expense.amount,
            "source": expense.get_source_display(),
            "delete_url": "expense_delete",
            "pk": expense.pk,
        }
        for expense in request.user.expenses.select_related("category")[:100]
    ]
    incomes = [
        {
            "kind": "income",
            "date": income.received_at,
            "title": income.title,
            "category": None,
            "amount": income.amount,
            "source": "Доход",
            "delete_url": "income_delete",
            "pk": income.pk,
        }
        for income in request.user.incomes.all()[:100]
    ]
    context["operations"] = sorted(
        expenses + incomes, key=lambda item: item["date"], reverse=True
    )[:100]
    return render(request, "transactions.html", context)


@login_required
def budgets(request):
    if request.method == "POST":
        form = BudgetLimitForm(request.POST, instance=request.user.profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Плановый лимит обновлён.")
            return redirect("budgets")
        messages.error(request, "Проверьте сумму лимита.")
    else:
        form = BudgetLimitForm(instance=request.user.profile)

    context = _dashboard_context(request)
    total = context["total"] or Decimal("0")
    budget_total = request.user.profile.monthly_budget_limit or Decimal("0.00")
    for item in context["by_category"]:
        if total > 0 and budget_total > 0:
            item["limit"] = (budget_total * item["total"] / total).quantize(Decimal("0.01"))
            used_percent = item["total"] / item["limit"] * Decimal("100")
        else:
            item["limit"] = Decimal("0.00")
            used_percent = Decimal("100") if item["total"] else Decimal("0")
        item["used_percent"] = min(int(used_percent.quantize(Decimal("1"))), 100)
    context["budget_form"] = form
    context["budget_total"] = budget_total
    context["budget_left"] = budget_total - total
    return render(request, "budgets.html", context)


@login_required
def goals(request):
    context = _dashboard_context(request)
    context["goals"] = request.user.goals.all()
    return render(request, "goals.html", context)


@login_required
def goal_create(request):
    if request.method == "POST":
        form = GoalForm(request.POST)
        if form.is_valid():
            goal = form.save(commit=False)
            goal.owner = request.user
            goal.save()
            messages.success(request, "Цель создана.")
            return redirect("goals")
    else:
        form = GoalForm()

    return render(request, "goal_form.html", {"form": form})


@login_required
def goal_update(request, pk):
    goal = get_object_or_404(Goal, pk=pk, owner=request.user)
    if request.method == "POST":
        form = GoalForm(request.POST, instance=goal)
        if form.is_valid():
            form.save()
            messages.success(request, "Цель обновлена.")
            return redirect("goals")
    else:
        form = GoalForm(instance=goal)

    return render(request, "goal_form.html", {"form": form, "goal": goal})


@login_required
@require_POST
def goal_delete(request, pk):
    goal = get_object_or_404(Goal, pk=pk, owner=request.user)
    goal.delete()
    messages.success(request, "Цель удалена.")
    return redirect("goals")


@login_required
def reports(request):
    context = _dashboard_context(request)
    context["expense_count"] = request.user.expenses.count()
    context["income_count"] = request.user.incomes.count()
    context["category_count"] = request.user.categories.count()
    return render(request, "reports.html", context)


@login_required
def settings_page(request):
    ensure_default_categories(request.user)
    return render(
        request,
        "settings.html",
        {
            "profile": request.user.profile,
            "salary_form": SalaryForm(instance=request.user.profile),
            "categories": request.user.categories.annotate(
                expense_count=Count("expenses")
            ),
        },
    )


@login_required
def expense_create(request):
    ensure_default_categories(request.user)
    if request.method == "POST":
        form = ExpenseForm(request.POST, user=request.user)
        if form.is_valid():
            expense = form.save(commit=False)
            expense.owner = request.user
            if not expense.category:
                expense.category = match_category(request.user, expense.title)
            expense.source = Expense.Source.WEB
            expense.save()
            messages.success(request, "Расход сохранён.")
            return redirect("dashboard")
    else:
        form = ExpenseForm(user=request.user)

    return render(request, "expense_form.html", {"form": form})


@login_required
@require_POST
def expense_quick_update(request, pk):
    expense = get_object_or_404(Expense, pk=pk, owner=request.user)
    form = ExpenseQuickUpdateForm(request.POST, instance=expense)
    if form.is_valid():
        form.save()
        messages.success(request, "Расход обновлён.")
    else:
        messages.error(request, "Проверьте сумму и время расхода.")
    return _redirect_back(request)


@login_required
@require_POST
def expense_delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk, owner=request.user)
    expense.delete()
    messages.success(request, "Расход удалён.")
    return _redirect_back(request)


@login_required
def category_list(request):
    ensure_default_categories(request.user)
    categories = request.user.categories.annotate(expense_count=Count("expenses"))
    return render(request, "category_list.html", {"categories": categories})


@login_required
def category_create(request):
    if request.method == "POST":
        form = CategoryForm(request.POST)
        if form.is_valid():
            category = form.save(commit=False)
            category.owner = request.user
            category.save()
            messages.success(request, "Категория создана.")
            return redirect("category_list")
    else:
        form = CategoryForm()

    return render(request, "category_form.html", {"form": form})


@login_required
def category_update(request, pk):
    category = get_object_or_404(Category, pk=pk, owner=request.user)
    if request.method == "POST":
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            messages.success(request, "Категория обновлена.")
            return redirect("category_list")
    else:
        form = CategoryForm(instance=category)

    return render(request, "category_form.html", {"form": form, "category": category})


@login_required
@require_POST
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk, owner=request.user)
    category.delete()
    messages.success(request, "Категория удалена. Старые расходы остались в истории.")
    return redirect("category_list")


@login_required
def profile(request):
    ensure_default_categories(request.user)
    return render(request, "profile.html", {"profile": request.user.profile})


@login_required
def open_telegram_bot(request):
    bot_username = get_bot_username()
    if not bot_username:
        messages.error(
            request,
            "Не удалось открыть бота. Укажите TELEGRAM_BOT_USERNAME в .env или проверьте TELEGRAM_BOT_TOKEN.",
        )
        return redirect("profile")

    start_code = quote(request.user.profile.telegram_link_code)
    return redirect(f"https://t.me/{bot_username}?start={start_code}")


def _is_superuser(user):
    return user.is_authenticated and user.is_active and user.is_superuser


@user_passes_test(_is_superuser)
def staff_overview(request):
    users = (
        User.objects.select_related("profile")
        .annotate(expense_count=Count("expenses"), expense_total=Sum("expenses__amount"))
        .order_by("-date_joined")[:100]
    )
    recent = Expense.objects.select_related("owner", "category")[:25]
    total_spend = Expense.objects.aggregate(total=Sum("amount"))["total"] or Decimal(
        "0.00"
    )
    return render(
        request,
        "staff_overview.html",
        {
            "users": users,
            "recent": recent,
            "total_spend": total_spend,
            "user_count": User.objects.count(),
        },
    )


@csrf_exempt
@require_POST
def telegram_webhook(request, secret=""):
    provided_secret = (
        request.headers.get("X-Telegram-Bot-Api-Secret-Token") or secret or ""
    )
    if not _secret_matches(provided_secret, settings.TELEGRAM_WEBHOOK_SECRET):
        return HttpResponseForbidden("Forbidden")

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"ok": False, "error": "Invalid JSON"}, status=400)

    result = process_telegram_update(payload)
    return JsonResponse(result)


@csrf_exempt
@require_POST
def internal_expense_api(request):
    expected_key = settings.INTERNAL_API_KEY
    provided_key = request.headers.get("X-API-Key", "")
    if not _secret_matches(provided_key, expected_key):
        return HttpResponseForbidden("Forbidden")

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"ok": False, "error": "Invalid JSON"}, status=400)

    username = payload.get("username")
    text = payload.get("text")
    user = get_object_or_404(User, username=username)

    try:
        expense = create_expense_from_text(user, text, source=Expense.Source.API)
    except ValueError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)

    return JsonResponse(
        {
            "ok": True,
            "expense": {
                "id": expense.id,
                "title": expense.title,
                "amount": str(expense.amount),
                "category": expense.category.name if expense.category else None,
            },
        },
        status=201,
    )
