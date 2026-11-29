import { FormEvent, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { api, ApiError, FieldErrors } from "../api";
import Field from "../components/Field";
import FormError from "../components/FormError";
import FormPage from "../components/FormPage";
import NeedsFieldset from "../components/NeedsFieldset";
import { NO_NEEDS } from "../needs";
import { useTitle } from "../useTitle";

/** Public sign-up for residents. No account: the captain's keyword puts them in the right group.
 *  Captains can share /join?keyword=MAPLE so the keyword is filled in. */
export default function Join() {
  useTitle("Join your neighbourhood.");
  const [searchParams] = useSearchParams();
  const [joinKeyword, setJoinKeyword] = useState((searchParams.get("keyword") ?? "").toUpperCase());
  const [address, setAddress] = useState("");
  const [phone, setPhone] = useState("");
  const [backupPhone, setBackupPhone] = useState("");
  const [needs, setNeeds] = useState(NO_NEEDS);
  const [notes, setNotes] = useState("");
  const [consent, setConsent] = useState(false);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [joined, setJoined] = useState<{ groupName: string; address: string } | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    setError(null);
    try {
      setJoined(
        await api<{ groupName: string; address: string }>("/api/join", "POST", {
          joinKeyword, address, phone, backupPhone, notes, consent, ...needs,
        }),
      );
      window.scrollTo(0, 0);
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) setError("Too many sign-ups from here. Try again in an hour.");
      else if (err instanceof ApiError && Object.keys(err.fieldErrors).length) setErrors(err.fieldErrors);
      else setError("Couldn't reach FireWatch. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  if (joined) {
    return (
      <FormPage>
        <p className="eyebrow">You're in</p>
        <h1>Welcome to {joined.groupName}.</h1>
        <p>
          We've added {joined.address}. During a wildfire check-in, your captain's text will ask if you're safe. Reply
          SAFE, HELP or AWAY.
        </p>
        <p className="flash flash-info">FireWatch doesn't replace official alerts. Always follow evacuation orders.</p>
        <p className="form-alt">
          You can reply STOP to any FireWatch text to stop getting them. <Link to="/privacy">Privacy</Link>
        </p>
      </FormPage>
    );
  }

  return (
    <FormPage>
      <p className="eyebrow">Community first</p>
      <h1>Join your neighbourhood.</h1>
      <p>Enter the keyword your street captain shared. No account or app needed: just a phone that gets texts.</p>
      <form className="form" onSubmit={handleSubmit} noValidate>
        <FormError message={error} />
        <Field id="joinKeyword" label="Group keyword" required autoFocus={!joinKeyword} maxLength={20}
          autoCapitalize="characters" autoComplete="off" spellCheck={false} placeholder="MAPLE"
          value={joinKeyword} onChange={(e) => setJoinKeyword(e.target.value.toUpperCase())} errors={errors.joinKeyword} />
        <Field id="address" label="Home address" autoComplete="street-address" required autoFocus={!!joinKeyword}
          maxLength={200} placeholder="123 Maple St, Kelowna" value={address}
          onChange={(e) => setAddress(e.target.value)} errors={errors.address}
          help="Include your town so your captain can find you on the map." />
        <Field id="phone" label="Mobile phone number" type="tel" autoComplete="tel" required placeholder="250-555-0123"
          value={phone} onChange={(e) => setPhone(e.target.value)} errors={errors.phone}
          help="Check-in texts go to this number." />
        <Field id="backupPhone" label="Backup phone number (optional)" type="tel" placeholder="Another household member"
          value={backupPhone} onChange={(e) => setBackupPhone(e.target.value)} errors={errors.backupPhone} />
        <NeedsFieldset legend="Does anyone at home need extra help? (optional)" value={needs} onChange={setNeeds} />
        <label htmlFor="notes">Anything else your captain should know? (optional)</label>
        <textarea id="notes" name="notes" rows={3} maxLength={500} value={notes} onChange={(e) => setNotes(e.target.value)}
          aria-invalid={errors.notes ? true : undefined} placeholder="For example: use the side door" />
        {errors.notes?.map((message) => <p key={message} className="field-error">{message}</p>)}
        <p className="field-help">Only your captain sees your needs and notes.</p>
        <label className="check">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)}
            aria-invalid={errors.consent ? true : undefined} />
          I agree to get check-in texts from my neighbourhood group. I can reply STOP at any time.
        </label>
        {errors.consent?.map((message) => <p key={message} className="field-error">{message}</p>)}
        <button type="submit" className="button primary" disabled={busy}>
          {busy ? "Joining…" : "Join group"}
        </button>
      </form>
      <p className="form-alt">
        <Link to="/privacy">How we protect your information</Link>
      </p>
    </FormPage>
  );
}
