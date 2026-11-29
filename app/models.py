"""All database tables. See the FireWatch schema design for the reasoning behind each rule."""
from flask_login import UserMixin
from datetime import datetime
from geoalchemy2 import Geography
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager

STATUSES = ("SAFE", "HELP", "AWAY", "UNCLEAR", "NO_REPLY")
PARSED_BY = ("keyword", "ai", "captain")
EVENT_SOURCES = ("manual", "official_order", "replay")
DIRECTIONS = ("in", "out")
FLAG_KINDS = ("other_household_at_risk", "pet_left_behind", "mobility_need", "other")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# ---------- Setup data: entered before an emergency, kept ----------


class User(UserMixin, db.Model):
    """A captain. Residents never have accounts."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    # Captain's own phone, for escalation alerts. Encrypted; looked up by keyed hash.
    phone_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    phone_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = _created_at()

    groups: Mapped[list["Group"]] = relationship(back_populates="captain")

    @validates("email")
    def _normalise_email(self, _key: str, value: str) -> str:
        return value.strip().lower()

    @validates("name")
    def _normalise_name(self, _key: str, value: str) -> str:
        return " ".join(value.split())

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    return db.session.get(User, int(user_id))


class Group(db.Model):
    """A street or neighbourhood run by one captain, optionally helped by sub-captains."""

    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    join_keyword: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    captain_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = _created_at()

    captain: Mapped[User] = relationship(back_populates="groups")
    households: Mapped[list["Household"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", passive_deletes=True
    )
    events: Mapped[list["Event"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", passive_deletes=True
    )
    sub_captains: Mapped[list["SubCaptain"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", passive_deletes=True
    )

    @validates("join_keyword")
    def _normalise_keyword(self, _key: str, value: str) -> str:
        return value.strip().upper()


class SubCaptain(db.Model):
    """Another captain who helps run a group, so a check-in doesn't depend on one person.

    They can see the dashboard and households, start and end a check-in, mark statuses, and
    get the same alert texts. Only the group's captain changes the group, its households or
    its sub-captains (see require_group_access and require_group_owner in app/security.py).
    """

    __tablename__ = "sub_captains"
    __table_args__ = (UniqueConstraint("group_id", "user_id", name="uq_sub_captains_group_user"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = _created_at()

    group: Mapped[Group] = relationship(back_populates="sub_captains")
    user: Mapped[User] = relationship()


class Household(db.Model):
    """One home in one group. Needs data is visible to the captain only."""

    __tablename__ = "households"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    address: Mapped[str] = mapped_column(Text, nullable=False)
    # GeoAlchemy2 creates the GiST index for this column automatically.
    location = mapped_column(Geography(geometry_type="POINT", srid=4326), nullable=True)
    needs_mobility: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    needs_no_vehicle: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_pets: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    needs_medical_equipment: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = _created_at()

    group: Mapped[Group] = relationship(back_populates="households")
    contacts: Mapped[list["Contact"]] = relationship(
        back_populates="household", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def has_priority_needs(self) -> bool:
        return self.needs_mobility or self.needs_no_vehicle or self.needs_medical_equipment


class Contact(db.Model):
    """A phone number for a household, stored encrypted and looked up by keyed hash."""

    __tablename__ = "contacts"
    __table_args__ = (
        UniqueConstraint("household_id", "phone_hash", name="uq_contacts_household_phone"),
        # A phone is the main contact for at most one household, so a reply maps to one check-in.
        Index(
            "uq_contacts_main_phone",
            "phone_hash",
            unique=True,
            postgresql_where="is_backup = false",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    household_id: Mapped[int] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    phone_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    phone_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    is_backup: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = _created_at()

    household: Mapped[Household] = relationship(back_populates="contacts")


# ---------- Emergency data: deleted after All clear + retention ----------


class Event(db.Model):
    """One check-in run for one group. Active while ended_at is null."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(_in("source", EVENT_SOURCES), name="ck_events_source"),
        Index(
            "uq_events_one_active_per_group",
            "group_id",
            unique=True,
            postgresql_where="ended_at IS NULL",
        ),
        Index("ix_events_purge_after", "purge_after", postgresql_where="purge_after IS NOT NULL"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    order_polygon = mapped_column(
        Geography(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True
    )
    started_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    purge_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    group: Mapped[Group] = relationship(back_populates="events")
    checkins: Mapped[list["CheckIn"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )
    messages: Mapped[list["Message"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )
    flags: Mapped[list["Flag"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def is_active(self) -> bool:
        return self.ended_at is None


class CheckIn(db.Model):
    """Current status of one household in one event. Created as NO_REPLY when the event starts."""

    __tablename__ = "checkins"
    __table_args__ = (
        UniqueConstraint("event_id", "household_id", name="uq_checkins_event_household"),
        CheckConstraint(_in("status", STATUSES), name="ck_checkins_status"),
        CheckConstraint(
            f"parsed_by IS NULL OR {_in('parsed_by', PARSED_BY)}", name="ck_checkins_parsed_by"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    household_id: Mapped[int] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="NO_REPLY")
    parsed_by: Mapped[str | None] = mapped_column(String(10))
    raw_text: Mapped[str | None] = mapped_column(Text)
    ai_flags: Mapped[dict | None] = mapped_column(JSONB)
    reminders_sent: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    event: Mapped[Event] = relationship(back_populates="checkins")
    household: Mapped[Household] = relationship()


class Message(db.Model):
    """Every text sent or received during an event. No phone numbers stored here."""

    __tablename__ = "messages"
    __table_args__ = (CheckConstraint(_in("direction", DIRECTIONS), name="ck_messages_direction"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[int | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    direction: Mapped[str] = mapped_column(String(3), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # Unique so a retried Twilio webhook can't record the same reply twice.
    twilio_sid: Mapped[str | None] = mapped_column(String(64), unique=True)
    delivery_status: Mapped[str | None] = mapped_column(String(12))
    created_at: Mapped[datetime] = _created_at()

    event: Mapped[Event] = relationship(back_populates="messages")
    contact: Mapped[Contact | None] = relationship()


class Flag(db.Model):
    """Something a reply says about another household or a need, for the captain to review."""

    __tablename__ = "flags"
    __table_args__ = (
        CheckConstraint(_in("kind", FLAG_KINDS), name="ck_flags_kind"),
        Index("ix_flags_open_by_event", "event_id", postgresql_where="resolved = false"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    household_id: Mapped[int | None] = mapped_column(
        ForeignKey("households.id", ondelete="SET NULL"), index=True
    )
    reported_by_household_id: Mapped[int | None] = mapped_column(
        ForeignKey("households.id", ondelete="SET NULL"), index=True
    )
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = _created_at()

    event: Mapped[Event] = relationship(back_populates="flags")
    household: Mapped[Household | None] = relationship(foreign_keys=[household_id])
    reported_by: Mapped[Household | None] = relationship(foreign_keys=[reported_by_household_id])
