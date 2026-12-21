from django.contrib.auth.backends import ModelBackend
from django.db.models import Case, IntegerField, Q, Value, When

from .models import User


class EmailBackend(ModelBackend):
    """Log in with an e-mail address (or a username, e.g. for the Django admin).

    An inactive account with a correct password is returned, so the log-in form
    can show "This account is inactive" instead of a generic error. Sessions of
    inactive users are still rejected by ``get_user``.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        login = username if username is not None else kwargs.get("email")
        if not login or password is None:
            return None
        login = login.strip()
        user = (
            User.objects.filter(Q(email__iexact=login) | Q(username__iexact=login))
            .annotate(
                email_match=Case(
                    When(email__iexact=login, then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                )
            )
            .order_by("email_match", "pk")
            .first()
        )
        if user is None:
            # Same timing as a wrong password, so e-mails cannot be guessed.
            User().set_password(password)
            return None
        if user.check_password(password):
            return user
        return None

    def get_user(self, user_id):
        try:
            user = User._default_manager.get(pk=user_id)
        except User.DoesNotExist:
            return None
        return user if self.user_can_authenticate(user) else None
