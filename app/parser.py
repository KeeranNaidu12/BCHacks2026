"""Turn a reply text into SAFE / HELP / AWAY / UNCLEAR with keywords only.

Biased toward HELP: a wrong HELP costs the captain a phone call, a wrong SAFE
can cost a life. Anything ambiguous is UNCLEAR and gets a "please reply" text
(and later goes to the AI parser).
"""
import re
from dataclasses import dataclass

HELP_WORDS = {"help", "sos", "stuck", "trapped", "injured", "hurt", "emergency", "need", "cant get out", "cannot get out", "blocked", "no gas", "wont start", "on fire"}
HELP_PHRASES = ("not safe", "not ok", "not okay", "cant leave", "cannot leave", "no car", "no ride",
                "cant get out", "cannot get out", "no gas", "wont start", "on fire")
SAFE_WORDS = {"safe", "ok", "okay", "fine", "evacuated", "left",}
AWAY_WORDS = {"away", "gone", "travelling", "traveling", "vacation"}
AWAY_PHRASES = ("not home", "not at home", "not there", "out of town")


@dataclass(frozen=True)
class ParseResult:
    status: str  # SAFE | HELP | AWAY | UNCLEAR
    confident: bool  # True only for a bare keyword like "safe" or "HELP!"


def normalize(text: str) -> str:
    text = (text or "").lower().replace("’", "'").replace("'", "")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _has_phrase(text: str, phrases) -> bool:
    return any(re.search(rf"\b{re.escape(p)}\b", text) for p in phrases)


def parse_reply(body: str) -> ParseResult:
    text = normalize(body)
    if not text:
        return ParseResult("UNCLEAR", False)
    bare = len(text.split()) == 1
    # "we don't need anything" isn't a call for help.
    text = re.sub(r"\b(dont|do not|no) need\b", " ", text)

    words = set(text.split())

    if words & HELP_WORDS or _has_phrase(text, HELP_PHRASES):
        return ParseResult("HELP", bare)

    away = bool(words & AWAY_WORDS) or _has_phrase(text, AWAY_PHRASES)
    # "out of town" means away, so its "out" mustn't also count as safe.
    safe_text = text
    for p in AWAY_PHRASES:
        safe_text = re.sub(rf"\b{re.escape(p)}\b", " ", safe_text)
    safe = bool(set(safe_text.split()) & SAFE_WORDS)

    if away:  # "safe, we're away" -> AWAY: not home and fine
        return ParseResult("AWAY", bare)
    if safe:
        return ParseResult("SAFE", bare)
    return ParseResult("UNCLEAR", False)
