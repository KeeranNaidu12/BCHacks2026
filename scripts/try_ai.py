"""Send one reply to the AI and show what Roll Call would do with it. Nothing is saved.

    python scripts/try_ai.py "we're out but mrs dubois next door has no ride"

Needs AI_PROVIDER=groq and GROQ_API_KEY in the environment (.env). Uses app/ai_prompt.py
if it exists; otherwise a minimal stand-in prompt that only checks the connection works.
The real prompt is the data scientist's job.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402
from app.ai_parser import AIUnavailable, decide_status, get_ai_provider, load_build_messages, parse_answer  # noqa: E402
from app.models import FLAG_KINDS  # noqa: E402
from app.parser import parse_reply  # noqa: E402

STAND_IN = (
    "You read replies to a wildfire check-in text. Answer with JSON only: "
    '{"status": "SAFE"|"HELP"|"AWAY"|"UNCLEAR", "confidence": 0-1, '
    '"flags": [{"kind": one of ' + ", ".join(FLAG_KINDS) + ', "note": "short note for the captain"}]}. '
    "Status is about the sender's own household. Flags are about other people, pets or needs they mention."
)


def stand_in_messages(text):
    return [{"role": "system", "content": STAND_IN}, {"role": "user", "content": text}]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    text = " ".join(sys.argv[1:])
    with create_app().app_context():
        provider = get_ai_provider()
        if provider is None:
            sys.exit("AI_PROVIDER is 'none'. Set AI_PROVIDER=groq and GROQ_API_KEY first.")
        build = load_build_messages()
        if build is None:
            print("(app/ai_prompt.py isn't there yet: using a stand-in prompt)\n")
            build = stand_in_messages
        keyword = parse_reply(text).status
        try:
            raw = provider.complete(build(text))
        except AIUnavailable as exc:
            sys.exit(f"Model call failed: {exc}\nCheck GROQ_API_KEY, and that AI_MODEL exists in the Groq console.")
        answer = parse_answer(raw)
        print("Keywords say: ", keyword)
        print("Model answered:", raw)
        if answer is None:
            sys.exit("That doesn't match the agreed format, so Roll Call would ignore it and retry.")
        print("Roll Call would set status:", decide_status(keyword, answer, 0.8))
        print("Flags for the captain:     ", json.dumps([f.__dict__ for f in answer.flags]) or "none")


if __name__ == "__main__":
    main()
