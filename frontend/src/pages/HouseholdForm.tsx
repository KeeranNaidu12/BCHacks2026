import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api, ApiError, FieldErrors, Household } from "../api";
import Field from "../components/Field";
import FormError from "../components/FormError";
import FormPage from "../components/FormPage";
import NeedsFieldset from "../components/NeedsFieldset";
import { useFlash } from "../flash";
import { needsOf, NO_NEEDS } from "../needs";
import { useTitle } from "../useTitle";

const OFFLINE = "Couldn't reach FireWatch. Check your connection and try again.";

/** The captain corrects a household's address, needs or notes, or removes it. */
export default function HouseholdForm() {
  useTitle("Edit household");
  const { id } = useParams();
  const navigate = useNavigate();
  const { flashNext } = useFlash();

  const [household, setHousehold] = useState<Household | null>(null);
  const [address, setAddress] = useState("");
  const [needs, setNeeds] = useState(NO_NEEDS);
  const [notes, setNotes] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmingRemove, setConfirmingRemove] = useState(false);

  useEffect(() => {
    api<{ household: Household }>(`/api/households/${id}`)
      .then(({ household }) => {
        setHousehold(household);
        setAddress(household.address);
        setNeeds(needsOf(household));
        setNotes(household.notes ?? "");
      })
      .catch((err) =>
        setError(
          err instanceof ApiError && err.status === 404
            ? "That household doesn't exist, or it isn't in one of your groups."
            : "Couldn't load this household. Refresh the page to try again.",
        ),
      );
  }, [id]);

  const listUrl = household ? `/groups/${household.groupId}/households` : "/groups";

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    setError(null);
    try {
      const { household: saved } = await api<{ household: Household }>(`/api/households/${id}`, "PUT", {
        address, notes, ...needs,
      });
      flashNext({
        text: saved.lat === null ? `Saved ${saved.address}, but it couldn't be placed on the map.` : `Saved ${saved.address}.`,
        kind: saved.lat === null ? "error" : "info",
      });
      navigate(listUrl);
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length) setErrors(err.fieldErrors);
      else setError(err instanceof ApiError ? err.message : OFFLINE);
    } finally {
      setBusy(false);
    }
  }

  async function handleRemove() {
    setBusy(true);
    setError(null);
    try {
      await api(`/api/households/${id}`, "DELETE");
      flashNext({ text: `Removed ${household?.address}.`, kind: "info" });
      navigate(listUrl);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : OFFLINE);
      setConfirmingRemove(false);
    } finally {
      setBusy(false);
    }
  }

  const loaded = household !== null;
  return (
    <FormPage>
      <p className="eyebrow">Captain workspace</p>
      <h1>Edit household.</h1>
      <p>Phone numbers can't be changed here. To change one, remove the household and ask them to join again.</p>
      <form className="form" onSubmit={handleSubmit} noValidate aria-busy={!loaded}>
        <FormError message={error} />
        {household && (
          <>
            <p className="field-label">Phone</p>
            <p className="field-static">
              {household.phone}
              {household.backupPhone && ` · backup ${household.backupPhone}`}
            </p>
          </>
        )}
        <Field id="address" label="Home address" required disabled={!loaded} maxLength={200}
          value={address} onChange={(e) => setAddress(e.target.value)} errors={errors.address}
          help={household?.lat === null ? "This address isn't on the map yet. Adding the town usually fixes it." : undefined} />
        <NeedsFieldset legend="Needs" value={needs} onChange={setNeeds} disabled={!loaded} />
        <label htmlFor="notes">Notes</label>
        <textarea id="notes" name="notes" rows={3} maxLength={500} disabled={!loaded} value={notes}
          onChange={(e) => setNotes(e.target.value)} aria-invalid={errors.notes ? true : undefined} />
        {errors.notes?.map((message) => <p key={message} className="field-error">{message}</p>)}
        <button type="submit" className="button primary" disabled={busy || !loaded}>
          {busy && !confirmingRemove ? "Saving…" : "Save changes"}
        </button>
      </form>

      {loaded && (
        <section className="danger-zone" aria-labelledby="remove-heading">
          <h2 id="remove-heading">Remove this household</h2>
          {confirmingRemove ? (
            <>
              <p>This deletes {household.address} and its phone numbers from your group. Are you sure?</p>
              <div className="actions">
                <button type="button" className="button danger" onClick={handleRemove} disabled={busy}>
                  {busy ? "Removing…" : "Yes, remove it"}
                </button>
                <button type="button" className="button outline" onClick={() => setConfirmingRemove(false)} disabled={busy}>
                  Cancel
                </button>
              </div>
            </>
          ) : (
            <button type="button" className="button outline" onClick={() => setConfirmingRemove(true)}>
              Remove household
            </button>
          )}
        </section>
      )}

      <p className="form-alt">
        <Link to={listUrl}>Back to households</Link>
      </p>
    </FormPage>
  );
}
