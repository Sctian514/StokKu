from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView, TemplateView, UpdateView

from .forms import AccountCreateForm, AccountEditForm
from .models import User
from .permissions import AdminRequiredMixin


class HomeView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/home.html"

    def get(self, request, *args, **kwargs):
        if request.user.role == User.Role.ADMIN:
            return redirect("reports:dashboard")
        return super().get(request, *args, **kwargs)


class AccountListView(AdminRequiredMixin, ListView):
    model = User
    ordering = "username"
    paginate_by = 25
    template_name = "accounts/list.html"
    context_object_name = "accounts"


class AccountCreateView(AdminRequiredMixin, SuccessMessageMixin, CreateView):
    form_class = AccountCreateForm
    template_name = "accounts/form.html"
    success_url = reverse_lazy("accounts:list")
    success_message = "Akun berhasil dibuat."


class AccountEditView(AdminRequiredMixin, SuccessMessageMixin, UpdateView):
    model = User
    context_object_name = "account"
    form_class = AccountEditForm
    template_name = "accounts/form.html"
    success_url = reverse_lazy("accounts:list")
    success_message = "Perubahan akun disimpan."
