from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse

from .models import User


def require_operator(actor: User | AnonymousUser, *, admin_only: bool = False) -> None:
    roles = (User.Role.ADMIN,) if admin_only else User.Role.values
    if (
        not actor.is_authenticated
        or not actor.pk
        or not actor.is_active
        or actor.role not in roles
    ):
        raise PermissionDenied("Anda tidak memiliki akses untuk tindakan ini.")


class AdminRequiredMixin(LoginRequiredMixin):
    def dispatch(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        if request.user.is_authenticated:
            require_operator(request.user, admin_only=True)
        return super().dispatch(request, *args, **kwargs)


def admin_required(view):
    @login_required
    @wraps(view)
    def checked(request, *args, **kwargs):
        require_operator(request.user, admin_only=True)
        return view(request, *args, **kwargs)

    return checked
