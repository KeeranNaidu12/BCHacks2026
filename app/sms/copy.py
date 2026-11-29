"""Every text FireWatch sends.

Rules: plain ASCII only (one curly quote or em dash switches the whole text to UCS-2,
which cuts a segment from 160 to 70 characters), keep each under 160, and never say
"evacuate": FireWatch does not issue orders.

The one exception is ACK_TRANSLATIONS: a confirmation in the resident's own language after the
AI reads their reply. Spanish stays ASCII (no accents); Hindi, Chinese and Punjabi need UCS-2, so
they're kept short. These are fixed, human-written texts: the AI only picks the language.
Have a native speaker check any change to them.
"""

REPLY_OPTIONS = "Reply SAFE, HELP or AWAY (not home)."


def checkin(group: str) -> str:
    return f"FireWatch - {group}: wildfire check-in from your street captain. {REPLY_OPTIONS} Follow official alerts."


def reminder(group: str) -> str:
    return f"FireWatch - {group}: we haven't heard from you yet. {REPLY_OPTIONS}"


def unclear() -> str:
    return f"FireWatch: got it, your captain will see your message. If you can, reply SAFE, HELP or AWAY (not home)."


ACK_STATUSES = ("SAFE", "HELP", "AWAY")

ACK_TRANSLATIONS = {
    "es": {  # Spanish
        "SAFE": "FireWatch: gracias, esta marcado como SAFE (a salvo).",
        "AWAY": "FireWatch: gracias, esta marcado como AWAY (fuera de casa).",
        "HELP": "FireWatch: avisamos a su capitan. Si esta en peligro inmediato, llame al 911.",
    },
    "hi": {  # Hindi
        "SAFE": "FireWatch: धन्यवाद, आप सुरक्षित (SAFE) दर्ज हैं।",
        "AWAY": "FireWatch: धन्यवाद, आप घर से बाहर (AWAY) दर्ज हैं।",
        "HELP": "FireWatch: कैप्टन को सूचना दी गई। तुरंत खतरा हो तो 911 पर कॉल करें।",
    },
    "zh": {  # Chinese (Simplified, for Mandarin speakers)
        "SAFE": "FireWatch：谢谢，您已标记为安全（SAFE）。",
        "AWAY": "FireWatch：谢谢，您已标记为不在家（AWAY）。",
        "HELP": "FireWatch：已通知您的街区负责人。如有紧急危险，请拨打911。",
    },
    "pa": {  # Punjabi (Gurmukhi)
        "SAFE": "FireWatch: ਧੰਨਵਾਦ, ਤੁਸੀਂ ਸੁਰੱਖਿਅਤ (SAFE) ਦਰਜ ਹੋ।",
        "AWAY": "FireWatch: ਧੰਨਵਾਦ, ਤੁਸੀਂ ਘਰੋਂ ਬਾਹਰ (AWAY) ਦਰਜ ਹੋ।",
        "HELP": "FireWatch: ਕੈਪਟਨ ਨੂੰ ਸੂਚਿਤ ਕੀਤਾ ਗਿਆ। ਖਤਰਾ ਹੋਵੇ ਤਾਂ 911 'ਤੇ ਕਾਲ ਕਰੋ।",
    },
}


def ack(status: str, language: str | None = None) -> str:
    """The confirmation for a status, in the resident's language if we have it, else English."""
    translated = ACK_TRANSLATIONS.get(language or "", {}).get(status)
    if translated:
        return translated
    return {
        "SAFE": "FireWatch: thanks, you're marked SAFE.",
        "AWAY": "FireWatch: thanks, you're marked AWAY (not home).",
        "HELP": "FireWatch: your captain has been alerted. If you're in immediate danger, call 911.",
    }[status]


def no_active_checkin() -> str:
    return "FireWatch: there's no check-in running right now. Follow official alerts."


def all_clear(group: str) -> str:
    return f"FireWatch - {group}: your captain has closed this check-in. Follow official alerts for updates."


def captain_help(group: str, address: str) -> str:
    return f"FireWatch - {group}: {address} replied HELP. Open your dashboard."


def captain_no_reply(group: str, count: int, minutes: int) -> str:
    noun = "household hasn't" if count == 1 else "households haven't"
    return f"FireWatch - {group}: {count} {noun} replied after {minutes} min. Open your dashboard."
