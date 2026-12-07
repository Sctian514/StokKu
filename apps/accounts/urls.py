from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from .forms import LoginForm
from .views import AccountCreateView, AccountEditView, AccountListView, HomeView

app_name = "accounts"
urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path(
        "login/",
        LoginView.as_view(
            template_name="accounts/login.html",
            authentication_form=LoginForm,
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("users/", AccountListView.as_view(), name="list"),
    path("users/new/", AccountCreateView.as_view(), name="create"),
    path("users/<int:pk>/edit/", AccountEditView.as_view(), name="edit"),
]
