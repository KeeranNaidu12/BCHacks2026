"""Score the AI reply reader against eval/cases.csv.

Runs each message through the same steps as FireWatch (keyword parser in the webhook, then the
worker's AI parser and decide_status) and compares the status FireWatch would store, and the
flags it would save, with the answer.

    docker compose exec backend python eval/run_eval.py
    docker compose exec backend python eval/run_eval.py --delay 0   # no pause between calls

Needs AI_PROVIDER=groq and GROQ_API_KEY in .env. Makes real Groq calls (one per message that isn't a bare keyword).
"""
import argparse
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402
from app.ai_parser import MAX_ATTEMPTS, AIUnavailable, _is_bare_keyword, decide_status, get_ai_provider, parse_answer  # noqa: E402
from app.ai_prompt import build_messages  # noqa: E402
from app.parser import parse_reply  # noqa: E402

CASES = Path(__file__).with_name("cases.csv")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=3.0, help="seconds between AI calls (free tier rate limit)")
    args = parser.parse_args()

    with CASES.open(newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))

    app = create_app()
    with app.app_context():
        if app.config.get("AI_PROVIDER") != "groq" or not app.config.get("GROQ_API_KEY"):
            sys.exit("Set AI_PROVIDER=groq and GROQ_API_KEY in .env, then docker compose up -d")
        provider = get_ai_provider()
        min_confidence = app.config.get("AI_MIN_CONFIDENCE", 0.8)

        status_ok = flags_ok = asked = failed = dangerous = 0
        misses = []
        for n, case in enumerate(cases, 1):
            text = case["text"]
            expected = case["expected_status"].strip().upper()
            expected_flags = {k.strip() for k in case["expected_flags"].split(";") if k.strip()}

            # The same steps as app/webhooks/routes.py, then the worker's run_ai_parser
            keyword = parse_reply(text)
            answer = None
            if keyword.status == "UNCLEAR" or not _is_bare_keyword(text):
                asked += 1
                for attempt in range(1, MAX_ATTEMPTS + 1):  # the worker retries too
                    try:
                        answer = parse_answer(provider.complete(build_messages(text)))
                        error = None if answer else "answer didn't match the format"
                    except AIUnavailable as exc:
                        error = str(exc)
                    if answer is not None:
                        break
                    print(f"      attempt {attempt} failed: {error[:120]}")
                    time.sleep(args.delay * 3 * attempt)  # back off, usually a rate limit
                if answer is None:
                    failed += 1
                time.sleep(args.delay)
            status = decide_status(keyword.status, answer, min_confidence) if answer else keyword.status
            parsed_by = "ai" if status != keyword.status else "keyword"
            got_flags = {f.kind for f in answer.flags} if answer else set()

            correct = status == expected and got_flags == expected_flags
            status_ok += status == expected
            flags_ok += got_flags == expected_flags
            if expected == "HELP" and status in ("SAFE", "AWAY"):
                dangerous += 1
            if not correct:
                misses.append((n, case, status, parsed_by, got_flags))
            print(f"{n:>3}/{len(cases)} {'✓' if correct else '✗'} {text[:60]}")

    total = len(cases)
    print("\nMisses:")
    for n, case, status, parsed_by, got_flags in misses:
        print(f"  #{n} [{case['language']}] {case['text']}")
        print(f"      expected {case['expected_status']} {case['expected_flags'] or '-'}"
              f" | got {status} (by {parsed_by}) {';'.join(sorted(got_flags)) or '-'}")
    print(f"""
Status correct:   {status_ok}/{total} ({status_ok / total:.0%})
Flags correct:    {flags_ok}/{total} ({flags_ok / total:.0%})
HELP shown as SAFE/AWAY (dangerous): {dangerous}
Sent to the AI:   {asked}   AI failed (kept keyword result): {failed}""")


if __name__ == "__main__":
    main()