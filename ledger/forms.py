from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone

from .models import Category, Expense, Goal, Income, UserProfile


TEXT_INPUT_CLASS = "form-control"
MONEY_INPUT_ATTRS = {
    "class": TEXT_INPUT_CLASS,
    "inputmode": "decimal",
}


def _money_attrs(**extra):
    return {**MONEY_INPUT_ATTRS, **extra}


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(
        label="Email",
        required=False,
        widget=forms.EmailInput(
            attrs={
                "class": TEXT_INPUT_CLASS,
                "autocomplete": "email",
                "placeholder": "mail@example.com",
            }
        ),
    )

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")
        labels = {
            "username": "Логин",
        }
        widgets = {
            "username": forms.TextInput(
                attrs={
                    "class": TEXT_INPUT_CLASS,
                    "autofocus": True,
                    "autocomplete": "username",
                    "placeholder": "Например: ernarlife",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].widget.attrs.update(
            {
                "class": TEXT_INPUT_CLASS,
                "autocomplete": "new-password",
                "placeholder": "Минимум 8 символов",
            }
        )
        self.fields["password2"].widget.attrs.update(
            {
                "class": TEXT_INPUT_CLASS,
                "autocomplete": "new-password",
                "placeholder": "Повторите пароль",
            }
        )


class StyledAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        label="Логин",
        widget=forms.TextInput(
            attrs={
                "class": TEXT_INPUT_CLASS,
                "autofocus": True,
                "autocomplete": "username",
                "placeholder": "Ваш логин",
            }
        ),
    )
    password = forms.CharField(
        label="Пароль",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": TEXT_INPUT_CLASS,
                "autocomplete": "current-password",
                "placeholder": "Ваш пароль",
            }
        ),
    )


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ("title", "amount", "category", "spent_at")
        labels = {
            "title": "Что купили",
            "amount": "Сумма",
            "category": "Категория",
            "spent_at": "Дата и время",
        }
        widgets = {
            "title": forms.TextInput(
                attrs={
                    "class": TEXT_INPUT_CLASS,
                    "autofocus": True,
                    "placeholder": "Например: бургер",
                }
            ),
            "amount": forms.NumberInput(
                attrs=_money_attrs(
                    min="0.01",
                    step="0.01",
                    placeholder="Например: 2500",
                )
            ),
            "spent_at": forms.DateTimeInput(
                attrs={"class": TEXT_INPUT_CLASS, "type": "datetime-local"}
            ),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].required = False
        self.fields["category"].empty_label = "Определить автоматически"
        self.fields["category"].widget.attrs.update({"class": TEXT_INPUT_CLASS})
        self.fields["category"].queryset = (
            user.categories.all() if user else Category.objects.none()
        )
        if not self.is_bound and not self.initial.get("spent_at"):
            self.initial["spent_at"] = timezone.localtime().strftime("%Y-%m-%dT%H:%M")


class ExpenseQuickUpdateForm(forms.ModelForm):
    spent_at = forms.DateTimeField(
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
    )

    class Meta:
        model = Expense
        fields = ("amount", "spent_at")
        labels = {
            "amount": "Сумма",
            "spent_at": "Дата и время",
        }
        widgets = {
            "amount": forms.NumberInput(attrs=_money_attrs(min="0.01", step="0.01")),
        }


class IncomeForm(forms.ModelForm):
    class Meta:
        model = Income
        fields = ("title", "amount", "received_at")
        labels = {
            "title": "Источник дохода",
            "amount": "Сумма",
            "received_at": "Дата и время",
        }
        widgets = {
            "title": forms.TextInput(
                attrs={
                    "class": TEXT_INPUT_CLASS,
                    "autofocus": True,
                    "placeholder": "Например: зарплата",
                }
            ),
            "amount": forms.NumberInput(
                attrs=_money_attrs(
                    min="0.01",
                    step="0.01",
                    placeholder="Например: 250000",
                )
            ),
            "received_at": forms.DateTimeInput(
                attrs={"class": TEXT_INPUT_CLASS, "type": "datetime-local"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound and not self.initial.get("received_at"):
            self.initial["received_at"] = timezone.localtime().strftime("%Y-%m-%dT%H:%M")


class SalaryForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ("monthly_salary",)
        labels = {
            "monthly_salary": "Зарплата в месяц",
        }
        widgets = {
            "monthly_salary": forms.NumberInput(
                attrs=_money_attrs(
                    min="0",
                    step="0.01",
                    placeholder="Например: 250000",
                )
            ),
        }


class BudgetLimitForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ("monthly_budget_limit",)
        labels = {
            "monthly_budget_limit": "Плановый лимит на месяц",
        }
        widgets = {
            "monthly_budget_limit": forms.NumberInput(
                attrs=_money_attrs(
                    min="0",
                    step="0.01",
                    placeholder="Например: 120000",
                )
            ),
        }


class GoalForm(forms.ModelForm):
    class Meta:
        model = Goal
        fields = ("name", "target_amount", "saved_amount", "deadline")
        labels = {
            "name": "Название цели",
            "target_amount": "Сколько нужно накопить",
            "saved_amount": "Уже накоплено",
            "deadline": "Срок",
        }
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": TEXT_INPUT_CLASS,
                    "autofocus": True,
                    "placeholder": "Например: отпуск",
                }
            ),
            "target_amount": forms.NumberInput(
                attrs=_money_attrs(
                    min="0.01",
                    step="0.01",
                    placeholder="Например: 500000",
                )
            ),
            "saved_amount": forms.NumberInput(
                attrs=_money_attrs(
                    min="0",
                    step="0.01",
                    placeholder="Например: 75000",
                )
            ),
            "deadline": forms.DateInput(
                attrs={"class": TEXT_INPUT_CLASS, "type": "date"}
            ),
        }


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "color", "keywords")
        labels = {
            "name": "Название",
            "color": "Цвет",
            "keywords": "Ключевые слова",
        }
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": TEXT_INPUT_CLASS,
                    "autofocus": True,
                    "placeholder": "Например: Еда",
                }
            ),
            "color": forms.TextInput(attrs={"class": "color-control", "type": "color"}),
            "keywords": forms.Textarea(
                attrs={
                    "class": TEXT_INPUT_CLASS,
                    "rows": 4,
                    "placeholder": "бургер, плов, кафе, ресторан",
                }
            ),
        }
