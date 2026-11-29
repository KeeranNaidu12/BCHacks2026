import { FormEvent, useEffect, useState } from "react";

import { api, ApiError, SubCaptain } from "../api";
import Field from "./Field";
import FormError from "./FormError";

const OFFLINE = "Couldn't reach FireWatch. Check your connection and try again.";

/** On a group's settings page: the captain adds or removes sub-captains, who help run check-ins. */
export default function SubCaptains({ groupId }: { groupId: string }) {
  const [subCaptains, setSubCaptains] = useState<SubCaptain[] | null>(null);
  const [email, setEmail] = useState("");
  const [emailErrors, setEmailErrors] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<{ subCaptains: SubCaptain[] }>(`/api/groups/${groupId}/subcaptains`)
      .then((data) => setSubCaptains(data.subCaptains))
      .catch(() => setError("Couldn't load the sub-captains. Refresh the page to try again."));
  }, [groupId]);

  async function handleAdd(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setEmailErrors([]);
    setError(null);
    setAdded(null);
    try {
      const { subCaptain } = await api<{ subCaptain: SubCaptain }>(`/api/groups/${groupId}/subcaptains`, "POST", { email });
      setSubCaptains((current) => [...(current ?? []), subCaptain]);
      setAdded(`Added ${subCaptain.name}. They'll see this group under My groups.`);
      setEmail("");
    } catch (err) {
      if (err instanceof ApiError && err.fieldErrors.email) setEmailErrors(err.fieldErrors.email);
      else setError(err instanceof ApiError ? err.message : OFFLINE);
    } finally {
      setBusy(false);
    }
  }

  async function handleRemove(sub: SubCaptain) {
    if (!window.confirm(`Remove ${sub.name} as a sub-captain? They'll stop seeing this group and getting its alerts.`)) return;
    setBusy(true);
    setError(null);
    setAdded(null);
    try {
      await api(`/api/groups/${groupId}/subcaptains/${sub.userId}`, "DELETE");
      setSubCaptains((current) => (current ?? []).filter((s) => s.userId !== sub.userId));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : OFFLINE);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="sub-captains" aria-labelledby="sub-captains-heading">
      <h2 id="sub-captains-heading">Sub-captains</h2>
      <p className="muted">
        Sub-captains help run check-ins: they see the dashboard and households, can start a check-in and mark
        statuses, and get the same alert texts as you. Only you can change the group.
      </p>
      <FormError message={error} />
      {added && <p className="flash flash-info" role="status">{added}</p>}

      {subCaptains === null && !error && <p className="muted">Loading…</p>}
      {subCaptains?.length === 0 && <p className="muted">No sub-captains yet.</p>}
      {subCaptains && subCaptains.length > 0 && (
        <ul className="sub-captain-list">
          {subCaptains.map((sub) => (
            <li key={sub.userId}>
              <span>
                <strong>{sub.name}</strong> <span className="muted">{sub.email}</span>
              </span>
              <button type="button" className="button outline" disabled={busy} onClick={() => handleRemove(sub)}
                aria-label={`Remove ${sub.name}`}>
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}

      <form className="form" onSubmit={handleAdd} noValidate>
        <Field id="subCaptainEmail" label="Add a sub-captain by email" type="email" autoComplete="off"
          placeholder="neighbour@example.com" value={email} onChange={(e) => setEmail(e.target.value)}
          errors={emailErrors} help="They need a FireWatch captain account first." />
        <button type="submit" className="button primary" disabled={busy || !email.trim()}>
          {busy ? "Adding…" : "Add sub-captain"}
        </button>
      </form>
    </section>
  );
}
