"""Captain accounts as a JSON API for the React frontend.

Every request that changes data must send the CSRF token from GET /api/csrf
in the X-CSRFToken header (Flask-WTF's CSRFProtect checks it).
"""
from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required, login_user, logout_user
from flask_wtf.csrf import generate_csrf
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.auth.forms import LoginForm, ProfileForm, SignupForm
from app.extensions import db, limiter, login_manager
from app.models import User
from app.security import decrypt_phone, encrypt_phone, normalise_phone, phone_hash

bp = Blueprint("auth", __name__, url_prefix="/api")

# Checked when the email doesn't exist, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = generate_password_hash("not-a-real-password")
_LOGIN_FAILED = "Email or password is incorrect."
_PHONE_TAKEN = "That phone number is already used by another captain."


def _user_json(user: User) -> dict:
    return {"id": user.id, "name": user.name, "email": user.email}


def _form(form_class):
    """Fill a WTForms form from the JSON body. CSRF is checked globally from the header."""
    payload = request.get_json(silent=True) or {}
    data = {key: value for key, value in payload.items() if isinstance(value, (str, bool))}
    return form_class(formdata=None, data=data, meta={"csrf": False})


def _invalid(errors: dict, status: int = 400):
    return jsonify(errors=errors), status


def _phone_taken(hashed_phone: str, except_user_id: int | None = None) -> bool:
    query = select(User.id).where(User.phone_hash == hashed_phone)
    if except_user_id is not None:
        query = query.where(User.id != except_user_id)
    return db.session.scalar(query) is not None


@login_manager.unauthorized_handler
def _unauthorized():
    return jsonify(error="Log in to continue."), 401


@bp.get("/csrf")
def csrf_token():
    return jsonify(csrfToken=generate_csrf())


@bp.get("/me")
def me():
    return jsonify(user=_user_json(current_user) if current_user.is_authenticated else None)


@bp.post("/signup")
@limiter.limit("10 per hour")
def signup():
    form = _form(SignupForm)
    if not form.validate():
        return _invalid(form.errors)

    email = form.email.data.strip().lower()
    e164 = normalise_phone(form.phone.data)
    hashed_phone = phone_hash(e164)
    if db.session.scalar(select(User.id).where(User.email == email)):
        return _invalid({"email": ["That email already has an account. Log in instead."]})
    if _phone_taken(hashed_phone):
        return _invalid({"phone": [_PHONE_TAKEN]})

    user = User(email=email, name=form.name.data, phone_encrypted=encrypt_phone(e164), phone_hash=hashed_phone)
    user.set_password(form.password.data)
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:  # someone signed up with the same email/phone a moment ago
        db.session.rollback()
        return _invalid({"email": ["That email or phone number already has an account."]})

    login_user(user)
    return jsonify(user=_user_json(user)), 201


@bp.post("/login")
@limiter.limit("10 per minute")
def login():
    form = _form(LoginForm)
    if not form.validate():
        return _invalid(form.errors)

    email = form.email.data.strip().lower()
    user = db.session.scalar(select(User).where(User.email == email))
    if user is None:
        check_password_hash(_DUMMY_HASH, form.password.data)
    elif user.check_password(form.password.data):
        login_user(user, remember=bool(form.remember.data))
        return jsonify(user=_user_json(user))
    return jsonify(error=_LOGIN_FAILED), 401


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    return "", 204


@bp.get("/account")
@login_required
def account():
    return jsonify(user=_user_json(current_user), phone=decrypt_phone(current_user.phone_encrypted))


@bp.put("/account")
@login_required
def update_account():
    """Edit name and the phone number that gets alerts."""
    form = _form(ProfileForm)
    if not form.validate():
        return _invalid(form.errors)

    e164 = normalise_phone(form.phone.data)
    hashed_phone = phone_hash(e164)
    if _phone_taken(hashed_phone, except_user_id=current_user.id):
        return _invalid({"phone": [_PHONE_TAKEN]})

    current_user.name = form.name.data
    if hashed_phone != current_user.phone_hash:
        current_user.phone_encrypted = encrypt_phone(e164)
        current_user.phone_hash = hashed_phone
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return _invalid({"phone": [_PHONE_TAKEN]})
    return jsonify(user=_user_json(current_user), phone=e164)
