from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.contrib.auth.password_validation import validate_password

from .models import SiteSettings, User
from .roles import RoleName


EMAIL_MAX_LENGTH = 150  # the e-mail is also the username (max 150)


class BootstrapMixin:
    """Add Bootstrap classes used by the shared base.html layout."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple)):
                css = "form-check-input"
            else:
                css = "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css}".strip()


def email_taken(email, exclude_pk=None):
    users = User.objects.filter(email__iexact=email) | User.objects.filter(username__iexact=email)
    if exclude_pk is not None:
        users = users.exclude(pk=exclude_pk)
    return users.exists()


class EmailFieldsMixin:
    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        instance = getattr(self, "instance", None)
        if email_taken(email, exclude_pk=instance.pk if instance and instance.pk else None):
            raise forms.ValidationError("An account with this e-mail address already exists.")
        return email


class RegistrationForm(BootstrapMixin, EmailFieldsMixin, forms.Form):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField(label="E-mail", max_length=EMAIL_MAX_LENGTH)
    password = forms.CharField(widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password_repeat = forms.CharField(
        label="Repeat password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        repeat = cleaned.get("password_repeat")
        if password and repeat and password != repeat:
            self.add_error("password_repeat", "The passwords do not match.")
        elif password:
            candidate = User(
                username=cleaned.get("email", ""),
                email=cleaned.get("email", ""),
                first_name=cleaned.get("first_name", ""),
                last_name=cleaned.get("last_name", ""),
            )
            try:
                validate_password(password, user=candidate)
            except forms.ValidationError as error:
                self.add_error("password", error)
        return cleaned


class LoginForm(BootstrapMixin, AuthenticationForm):
    username = forms.CharField(
        label="E-mail",
        max_length=254,
        widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "email"}),
    )
    error_messages = {
        "invalid_login": "Incorrect e-mail or password.",
        "inactive": "This account is inactive.",
    }


class ProfileForm(BootstrapMixin, EmailFieldsMixin, forms.ModelForm):
    email = forms.EmailField(label="E-mail", max_length=EMAIL_MAX_LENGTH)

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True


class PasswordForm(BootstrapMixin, PasswordChangeForm):
    pass


class UserForm(BootstrapMixin, EmailFieldsMixin, forms.ModelForm):
    email = forms.EmailField(label="E-mail", max_length=EMAIL_MAX_LENGTH)

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "is_active"]
        labels = {"is_active": "Active (the user can log in)"}
        help_texts = {"is_active": ""}


class RolesForm(BootstrapMixin, forms.Form):
    roles = forms.MultipleChoiceField(
        choices=RoleName.choices,
        widget=forms.CheckboxSelectMultiple,
        required=False,
        help_text="Participant is always kept.",
    )

    def clean_roles(self):
        return [RoleName(role) for role in self.cleaned_data["roles"]]


class SettingsForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = SiteSettings
        fields = ["site_name", "contact_email", "items_per_page"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["items_per_page"].widget.attrs.update(min=5, max=100)
