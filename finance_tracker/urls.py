from django.contrib import admin
from django.contrib.auth.views import LoginView
from django.urls import include, path

from ledger.forms import StyledAuthenticationForm

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "accounts/login/",
        LoginView.as_view(authentication_form=StyledAuthenticationForm),
        name="login",
    ),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("ledger.urls")),
]
