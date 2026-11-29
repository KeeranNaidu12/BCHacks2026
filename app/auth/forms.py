from flask_wtf import FlaskForm
from wtforms import BooleanField, EmailField, PasswordField, StringField, TelField
from wtforms.validators import DataRequired, Length, ValidationError

from app.security import normalise_phone

MIN_PASSWORD_LENGTH = 10


def _looks_like_email(_form, field) -> None:
    value = (field.data or "").strip()
    local, _, domain = value.partition("@")
    if not local or "." not in domain:
        raise ValidationError("Enter an email address, like name@example.com.")


def _valid_phone(_form, field) -> None:
    try:
        normalise_phone(field.data)
    except ValueError as error:
        raise ValidationError(str(error)) from error


def _name_field() -> StringField:
    return StringField("Your name", validators=[DataRequired(), Length(max=80)])


def _phone_field() -> TelField:
    return TelField("Mobile phone number", validators=[DataRequired(), Length(max=30), _valid_phone])


class SignupForm(FlaskForm):
    name = _name_field()
    email = EmailField("Email address", validators=[DataRequired(), Length(max=254), _looks_like_email])
    phone = _phone_field()
    password = PasswordField(
        "Create a password",
        validators=[
            DataRequired(),
            Length(min=MIN_PASSWORD_LENGTH, max=200, message=f"Use at least {MIN_PASSWORD_LENGTH} characters."),
        ],
    )


class LoginForm(FlaskForm):
    email = EmailField("Email address", validators=[DataRequired(), Length(max=254)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=200)])
    remember = BooleanField("Keep me logged in on this device")


class ProfileForm(FlaskForm):
    name = _name_field()
    phone = _phone_field()
