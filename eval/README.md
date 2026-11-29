# Roll Call — reply classification evaluation

## Merge

Copy `app/ai_prompt.py` and the `eval/` files into your repository root. No existing files are replaced. This patch uses `app/parser.py` from the uploaded BCHacks2026(2).zip as the baseline. It does not modify `ai_parser.py`, the worker, SMS routes, or models.

## Contract for Programmer B

`from app.ai_prompt import SYSTEM_PROMPT, OUTPUT_SCHEMA, build_messages`

Send only the synthetic or approved, privacy-minimized SMS text as untrusted user data, not account details. The proposed result is an object with `status`, `confidence` (`high` or `low`), and `flags` (three booleans plus nullable `language` and `note`). Confirm this exact field structure with B before integration; the original handoff specifies status and flags, but not a confidence representation. The model only suggests a sender label. A third-party report is a flag for human review. The backend must enforce schema validation, preserve existing HELP, map low-confidence AI outputs to UNCLEAR, handle failure as UNCLEAR (or preserve HELP), and avoid autonomous dispatch. Model confidence is not a calibrated probability. Raw SMS may itself contain identifiers; redact them before external processing, and do not send real resident messages in this evaluation.

## Run in PowerShell from repository root

```
python eval/evaluate.py
```

This requires only Python and writes `eval/results_keyword.json`. The bundled baseline report was generated against the parser in the supplied archive: 25/44 correct (56.82%), HELP recall 5/12 (41.67%), macro F1 0.5967, 1 HELP predicted SAFE/AWAY, 5 UNCLEAR predicted SAFE/AWAY. These are results on a deliberately challenging, synthetic, author-labelled sample, not population performance. Exact status agreement also penalizes conservative over-escalation; inspect the confusion matrix and safety errors separately.

For optional Groq evaluation, obtain a team-approved API key, set it locally as `GROQ_API_KEY` (never commit it), and run:

```
python eval/evaluate.py --groq
```

Default model: `openai/gpt-oss-20b`, strict JSON schema mode. Override with `--model` for a compatible model. Provider reference: https://console.groq.com/docs/structured-outputs . The script uses Python's standard library, no pip dependencies. It sends only the 44 synthetic SMS messages and prompt, not database records. It evaluates the raw AI labels, confidence-guarded labels, an UNCLEAR-only fallback (matching the current webhook routing plan), and an illustrative keyword+AI hybrid; reports API errors separately and treats failed cases as UNCLEAR in the AI metrics. Both hybrids never weaken keyword HELP. The alternative hybrid also routes non-confident non-HELP replies for review. The UNCLEAR-only fallback cannot fix wrong SAFE labels already produced by the keyword parser. The key safety metric `unsafe_safe_count` counts expected HELP or UNCLEAR replies marked SAFE; target zero, not guaranteed by prompting. Low confidence maps to UNCLEAR; existing HELP must be preserved by B in production. This is a proposed comparison, not a claim about B's eventual production code. `eval/results_groq.json` is generated only after running with a key. Do not report model performance until the API run has been completed; inspect errors before interpreting scores.

## Data and evaluation limitations

44 synthetic cases, with typos, negation, future plans, mixed signals, third-party reports, multilingual examples, transport/mobility needs and prompt injection. Labels represent the sender household. Three boolean flag labels are separately assessed. The test set is authored alongside the prompt; independent review and a fresh holdout set are required to establish stronger validity. The keyword parser can label benign third-party reports as HELP and vague acknowledgements as SAFE; do not reduce HELP in an automated system merely to improve accuracy. No classifier certifies safety. The captain reviews uncertain and flagged messages; official emergency services and alerts remain authoritative.

## Next tasks (not included)

- `app/geo.py`: spatial query scoped to a captain's authorized group, including boundary points.
- `scripts/load_orders.py`: use sourced evacuation order polygons, not wildfire perimeters; keep historical replay distinct from live operations.
- `scripts/replay.py`: isolated synthetic households and mock SMS only.
- `loadtest/`: local mock provider load testing; never target live SMS or public infrastructure.
