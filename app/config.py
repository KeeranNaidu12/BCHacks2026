import os


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing environment variable {name}. See .env.example.")
    return value

def _bool(name: str) -> bool:
    return os.environ.get(name, "false").lower() in {"1", "true", "yes"}

def _database_url() -> str:
    url = _require("DATABASE_URL")
    # Render/Railway hand out postgres://; psycopg v3 needs postgresql+psycopg://
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


class Config:
    def __init__(self) -> None:
        self.SECRET_KEY = _require("SECRET_KEY")
        self.SQLALCHEMY_DATABASE_URI = _database_url()
        self.REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
        self.RATELIMIT_STORAGE_URI = self.REDIS_URL
        self.PHONE_HASH_KEY = _require("PHONE_HASH_KEY")
        self.PHONE_ENC_KEY = _require("PHONE_ENC_KEY")
        self.SMS_PROVIDER = os.environ.get("SMS_PROVIDER", "mock")
        self.GEOCODER = os.environ.get("GEOCODER", "bc")  # "bc" or "none", see app/geocode.py
        # AI reply reader (app/ai_parser.py): "groq" or "none" (off)
        self.AI_PROVIDER = os.environ.get("AI_PROVIDER", "none")
        self.GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
        self.GROQ_MODEL = os.environ.get("GROQ_MODEL", "")  # empty = app/ai_parser.py's default
        self.TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "")
        self.TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "")
        self.TWILIO_FROM_NUMBER = os.environ.get("TWILIO_FROM_NUMBER", "")
        self.REMINDER_AFTER_MINUTES = int(os.environ.get("REMINDER_AFTER_MINUTES", "10"))
        self.CAPTAIN_ALERT_AFTER_MINUTES = int(os.environ.get("CAPTAIN_ALERT_AFTER_MINUTES", "20"))
        self.CAPTAIN_ALERT_NUMBER = os.environ.get("CAPTAIN_ALERT_NUMBER", "")  # until users have phones
        self.WORKER_POLL_SECONDS = float(os.environ.get("WORKER_POLL_SECONDS", "2"))
        self.RETENTION_HOURS = int(os.environ.get("RETENTION_HOURS", "72"))
        self.TRUST_PROXY = _bool("TRUST_PROXY")  # true behind ngrok / the host
        self.SESSION_COOKIE_HTTPONLY = True
        self.SESSION_COOKIE_SAMESITE = "Lax"
        self.SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE")


