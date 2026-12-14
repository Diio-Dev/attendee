from allauth.account.forms import AddEmailForm, ResetPasswordForm, SignupForm

from .adapters import validate_email_externally


class ExternallyValidatedEmailMixin:
    def clean_email(self):
        email = super().clean_email()
        validate_email_externally(email)
        return email


class StandardSignupForm(ExternallyValidatedEmailMixin, SignupForm):
    pass


class StandardAddEmailForm(ExternallyValidatedEmailMixin, AddEmailForm):
    pass


class StandardResetPasswordForm(ExternallyValidatedEmailMixin, ResetPasswordForm):
    pass
