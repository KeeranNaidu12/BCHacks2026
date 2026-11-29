"""Score the AI reply reader against eval/cases.csv.

Runs each message through the same steps as the SMS webhook (keywords, then the AI if the
keywords weren't sure, then combine) and compares the final status and flags with the answer.

    docker compose exec backend python eval/run_eval.py
    docker compose exec backend python eval/run_eval.py --delay 0   # no pause between calls

Needs AI_PROVIDER=groq and GROQ_API_KEY in .env. Makes real Groq calls (one per unclear message).
"""
import argparse
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402
from app.ai_parser import combine, read_reply  # noqa: E402
from app.parser import parse_reply  # noqa: E402

CASES = Path(__file__).with_name("cases.csv")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=2.0, help="seconds between AI calls (free tier rate limit)")
    args = parser.parse_args()

    with CASES.open(newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))

    app = create_app()
    with app.app_context():
        if app.config.get("AI_PROVIDER") != "groq" or not app.config.get("GROQ_API_KEY"):
            sys.exit("Set AI_PROVIDER=groq and GROQ_API_KEY in .env, then docker compose up -d")

        status_ok = flags_ok = asked = failed = dangerous = 0
        misses = []
        for n, case in enumerate(cases, 1):
            text = case["text"]
            expected = case["expected_status"].strip().upper()
            expected_flags = {k.strip() for k in case["expected_flags"].split(";") if k.strip()}

            # The same steps as app/webhooks/routes.py
            keyword = parse_reply(text)
            reading = None
            if not keyword.confident:
                asked += 1
                reading = read_reply(text)
                if reading is None:
                    failed += 1
                time.sleep(args.delay)
            status, parsed_by = combine(keyword.status, reading)
            got_flags = {f.kind for f in reading.flags} if reading else set()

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