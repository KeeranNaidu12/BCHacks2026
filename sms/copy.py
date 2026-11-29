"""Every text Roll Call sends.

Rules: plain ASCII only (one curly quote or em dash switches the whole text to UCS-2,
which cuts a segment from 160 to 70 characters), keep each under 160, and never say
"evacuate": Roll Call does not issue orders.
"""

REPLY_OPTIONS = "Reply SAFE, HELP or AWAY (not home)."


def checkin(group: str) -> str:
    return f"Roll Call - {group}: wildfire check-in from your street captain. {REPLY_OPTIONS} Follow official alerts."


def reminder(group: str) -> str:
    return f"Roll Call - {group}: we haven't heard from you yet. {REPLY_OPTIONS}"


def unclear() -> str:
    return f"Roll Call: sorry, we didn't understand. {REPLY_OPTIONS}"


def ack(status: str) -> str:
    return {
        "SAFE": "Roll Call: thanks, you're marked SAFE.",
        "AWAY": "Roll Call: thanks, you're marked AWAY (not home).",
        "HELP": "Roll Call: your captain has been alerted. If you're in immediate danger, call 911.",
    }[status]


def no_active_checkin() -> str:
    return "Roll Call: there's no check-in running right now. Follow official alerts."


def all_clear(group: str) -> str:
    return f"Roll Call - {group}: your captain has closed this check-in. Follow official alerts for updates."


def captain_help(group: str, address: str) -> str:
    return f"Roll Call - {group}: {address} replied HELP. Open your dashboard."


def captain_no_reply(group: str, count: int, minutes: int) -> str:
    noun = "household hasn't" if count == 1 else "households haven't"
    return f"Roll Call - {group}: {count} {noun} replied after {minutes} min. Open your dashboard."
