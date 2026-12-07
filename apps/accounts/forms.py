from typing import ClassVar

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import User


class LoginForm(AuthenticationForm):
    error_messages: ClassVar[dict[str, str]] = {
        "invalid_login": "Nama pengguna atau kata sandi salah, atau akun tidak aktif.",
        "inactive": "Nama pengguna atau kata sandi salah, atau akun tidak aktif.",
    }


class AccountCreateForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone", "role")
        labels: ClassVar[dict[str, str]] = {"role": "Peran", "phone": "Telepon"}


class AccountEditForm(forms.ModelForm):
    class Meta:
        model = User
        fields = (*AccountCreateForm.Meta.fields, "is_active")
        labels: ClassVar[dict[str, str]] = {
            **AccountCreateForm.Meta.labels,
            "is_active": "Akun aktif",
        }

    def clean_role(self) -> str:
        role = self.cleaned_data["role"]
        if self.instance.is_superuser and role != User.Role.ADMIN:
            raise forms.ValidationError("Superuser harus memiliki peran Admin.")
        return role

    def save(self, commit: bool = True) -> User:
        user = super().save(commit=False)
        if commit:
            user.save(update_fields=[*self.Meta.fields, "updated_at"])
        return user
