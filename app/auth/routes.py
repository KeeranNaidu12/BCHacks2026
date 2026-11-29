from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.auth.forms import LoginForm, ProfileForm, SignupForm
from app.extensions import db
from app.models import User
from app.security import decrypt_phone, encrypt_phone, normalise_phone, phone_hash

bp = Blueprint("auth", __name__)

# Checked when the email doesn't exist, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = generate_password_hash("not-a-real-password")
_LOGIN_FAILED = "Email or password is incorrect."
_PHONE_TAKEN = "That phone number is already used by another captain."


def _phone_taken(hashed_phone: str, except_user_id: int | None = None) -> bool:
    query = select(User.id).where(User.phone_hash == hashed_phone)
    if except_user_id is not None:
        query = query.where(User.id != except_user_id)
    return db.session.scalar(query) is not None


def safe_next(target: str | None) -> str:
    """Where to go after login. Only follow ?next= to a path on this site."""
    if target and target.startswith("/") and not target.startswith("//"):
        parts = urlsplit(target)
        if not parts.scheme and not parts.netloc:
            return target
    return url_for("dashboard.home")


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.home"))

    form = SignupForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        e164 = normalise_phone(form.phone.data)
        hashed_phone = phone_hash(e164)

        if db.session.scalar(select(User.id).where(User.email == email)):
            form.email.errors.append("That email already has an account. Log in instead.")
        elif _phone_taken(hashed_phone):
            form.phone.errors.append(_PHONE_TAKEN)
        else:
            user = User(
                email=email,
                name=form.name.data,
                phone_encrypted=encrypt_phone(e164),
                phone_hash=hashed_phone,
            )
            user.set_password(form.password.data)
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:  # someone signed up with the same email/phone a moment ago
                db.session.rollback()
                form.email.errors.append("That email or phone number already has an account.")
            else:
                login_user(user)
                flash("Your captain account is ready.", "info")
                return redirect(url_for("dashboard.home"))

    return render_template("auth/signup.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.home"))

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = db.session.scalar(select(User).where(User.email == email))
        if user is None:
            check_password_hash(_DUMMY_HASH, form.password.data)
        elif user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            return redirect(safe_next(request.args.get("next")))
        flash(_LOGIN_FAILED, "error")

    return render_template("auth/login.html", form=form)


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    flash("You have logged out.", "info")
    return redirect(url_for("dashboard.home"))


@bp.route("/account", methods=["GET", "POST"])
@login_required
def account():
    """Captain profile: edit name and the phone number that gets alerts."""
    form = ProfileForm()
    if request.method == "GET":
        form.name.data = current_user.name
        form.phone.data = decrypt_phone(current_user.phone_encrypted)

    if form.validate_on_submit():
        e164 = normalise_phone(form.phone.data)
        hashed_phone = phone_hash(e164)
        if _phone_taken(hashed_phone, except_user_id=current_user.id):
            form.phone.errors.append(_PHONE_TAKEN)
        else:
            current_user.name = form.name.data
            if hashed_phone != current_user.phone_hash:
                current_user.phone_encrypted = encrypt_phone(e164)
                current_user.phone_hash = hashed_phone
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                form.phone.errors.append(_PHONE_TAKEN)
            else:
                flash("Profile updated.", "info")
                return redirect(url_for("auth.account"))

    return render_template("auth/account.html", form=form)
