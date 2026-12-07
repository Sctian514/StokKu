import pytest
from django.conf import settings
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin() -> User:
    return User.objects.create_user("owner", role=User.Role.ADMIN)


@pytest.fixture
def staff() -> User:
    return User.objects.create_user("kasir", password="Kopi-hangat-427")


@pytest.mark.parametrize("route", ["home", "list", "create", "edit"])
def test_guest_redirected_to_login(client: Client, staff: User, route: str) -> None:
    url = reverse(f"accounts:{route}", args=[staff.pk] if route == "edit" else [])
    assert client.get(url).url == f"{reverse('accounts:login')}?next={url}"


def test_login_and_logout(staff: User) -> None:
    browser = Client(enforce_csrf_checks=True)
    login = reverse("accounts:login")
    logout = reverse("accounts:logout")
    assert browser.get(login).status_code == 200
    credentials = {"username": staff.username, "password": "Kopi-hangat-427"}
    assert browser.post(login, credentials).status_code == 403
    credentials["csrfmiddlewaretoken"] = browser.cookies[
        settings.CSRF_COOKIE_NAME
    ].value
    assert browser.post(login, credentials).url == reverse("accounts:home")
    home = browser.get(reverse("accounts:home"))
    assert staff.username in home.content.decode()
    assert "Kelola pengguna" not in home.content.decode()
    assert browser.get(logout).status_code == 405
    assert browser.post(logout).status_code == 403
    assert (
        browser.post(
            logout,
            {"csrfmiddlewaretoken": browser.cookies[settings.CSRF_COOKIE_NAME].value},
        ).url
        == login
    )
    assert "_auth_user_id" not in browser.session


@pytest.mark.parametrize(
    "active,password", [(True, "salah"), (False, "Kopi-hangat-427")]
)
def test_rejected_login(
    client: Client, staff: User, active: bool, password: str
) -> None:
    staff.is_active = active
    staff.save()
    response = client.post(
        reverse("accounts:login"), {"username": staff.username, "password": password}
    )
    assert response.context["form"].non_field_errors()
    assert "_auth_user_id" not in client.session


@pytest.mark.parametrize("route", ["list", "create", "edit"])
def test_staff_denied_direct_requests(client: Client, staff: User, route: str) -> None:
    client.force_login(staff)
    url = reverse(f"accounts:{route}", args=[staff.pk] if route == "edit" else [])
    assert client.get(url).status_code == 403
    assert client.post(url, {"role": "ADMIN"}).status_code == 403
    staff.refresh_from_db()
    assert staff.role == User.Role.STAFF


def test_admin_account_lifecycle(client: Client, admin: User) -> None:
    client.force_login(admin)
    create_url = reverse("accounts:create")
    assert client.get(create_url).status_code == 200
    password = "Kotak-teh-452!"
    data = {
        "username": "rina",
        "role": "STAFF",
        "password1": password,
        "password2": password,
        "is_superuser": "on",
        "is_staff": "on",
    }
    assert client.post(create_url, data).url == reverse("accounts:list")
    account = User.objects.get(username="rina")
    assert account.check_password(password)
    assert not account.is_superuser and not account.is_staff
    assert account.username in client.get(reverse("accounts:list")).content.decode()
    edit_url = reverse("accounts:edit", args=[account.pk])
    assert client.get(edit_url).status_code == 200
    data = {"username": "rina", "role": "ADMIN", "phone": "08123", "is_active": "on"}
    assert client.post(edit_url, data).status_code == 302
    other = Client()
    other.force_login(account)
    assert other.get(reverse("accounts:list")).status_code == 200
    data["role"] = "STAFF"
    assert client.post(edit_url, data).status_code == 302
    assert other.get(reverse("accounts:list")).status_code == 403
    del data["is_active"]
    assert client.post(edit_url, data).status_code == 302
    account.refresh_from_db()
    assert not account.is_active and account.phone == "08123"
    assert account.check_password(password)
    assert other.get(reverse("accounts:home")).status_code == 302


def test_invalid_account_not_saved(client: Client, admin: User) -> None:
    client.force_login(admin)
    response = client.post(
        reverse("accounts:create"),
        {
            "username": admin.username,
            "role": "ADMIN",
            "password1": "123",
            "password2": "456",
        },
    )
    assert response.status_code == 200
    assert {"username", "password2"} <= response.context["form"].errors.keys()
    assert User.objects.count() == 1
