from typing import Any

from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models

from config.models import TimestampedModel


class AccountManager(UserManager):
    def _create_user_object(
        self, username: str, email: str | None, password: str | None, **extra_fields: Any
    ) -> "User":
        if extra_fields.get("is_superuser"):
            extra_fields["role"] = self.model.Role.ADMIN
        return super()._create_user_object(username, email, password, **extra_fields)


class User(AbstractUser, TimestampedModel):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        STAFF = "STAFF", "Staf"

    role = models.CharField(max_length=5, choices=Role, default=Role.STAFF)
    phone = models.CharField(max_length=32, blank=True)
    objects = AccountManager()

    class Meta(AbstractUser.Meta):
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role__in=["ADMIN", "STAFF"]),
                name="accounts_user_valid_role",
            )
        ]
