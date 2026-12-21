from backend.modules.accounts.models import User
from backend.modules.accounts.roles import RoleName


PASSWORD = "Correct-Horse-42"


def create_account(email="anna@example.com", roles=(), active=True, first_name="Anna", last_name="Nowak"):
    user = User.objects.create_user(
        username=email, email=email, password=PASSWORD, first_name=first_name, last_name=last_name
    )
    if roles:
        user.set_roles(roles)
    if not active:
        user.deactivate()
    return user


def create_admin(email="admin@example.com"):
    return create_account(email=email, roles=[RoleName.ADMINISTRATOR], first_name="Ada", last_name="Admin")


def registration_data(**overrides):
    data = {
        "first_name": "Jan",
        "last_name": "Kowalski",
        "email": "jan@example.com",
        "password": PASSWORD,
        "password_repeat": PASSWORD,
    }
    data.update(overrides)
    return data
