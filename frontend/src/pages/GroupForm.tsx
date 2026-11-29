import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api, ApiError, FieldErrors, Group } from "../api";
import Field from "../components/Field";
import FormError from "../components/FormError";
import FormPage from "../components/FormPage";
import SubCaptains from "../components/SubCaptains";
import { useFlash } from "../flash";
import { useTitle } from "../useTitle";

const OFFLINE = "Couldn't reach FireWatch. Check your connection and try again.";

/** Create a group at /groups/new, or edit and delete one at /groups/:id/edit. */
export default function GroupForm() {
  const { id } = useParams();
  const editing = id !== undefined;
  useTitle(editing ? "Edit group" : "Create a group");
  const navigate = useNavigate();
  const { flashNext } = useFlash();

  const [name, setName] = useState("");
  const [joinKeyword, setJoinKeyword] = useState("");
  const [group, setGroup] = useState<Group | null>(null);
  const [loaded, setLoaded] = useState(!editing);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);

  useEffect(() => {
    if (!editing) return;
    api<{ group: Group }>(`/api/groups/${id}`)
      .then((data) => {
        setGroup(data.group);
        setName(data.group.name);
        setJoinKeyword(data.group.joinKeyword);
        setLoaded(true);
      })
      .catch((err) =>
        setError(
          err instanceof ApiError && err.status === 404
            ? "That group doesn't exist, or it isn't one of yours."
            : "Couldn't load this group. Refresh the page to try again.",
        ),
      );
  }, [editing, id]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    setError(null);
    try {
      const body = { name, joinKeyword };
      const data = editing
        ? await api<{ group: Group }>(`/api/groups/${id}`, "PUT", body)
        : await api<{ group: Group }>("/api/groups", "POST", body);
      flashNext({
        text: editing ? `Saved ${data.group.name}.` : `Created ${data.group.name}. Share the keyword ${data.group.joinKeyword} with your neighbours.`,
        kind: "info",
      });
      navigate("/groups");
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length) setErrors(err.fieldErrors);
      else if (err instanceof ApiError) setError(err.message);
      else setError(OFFLINE);
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete() {
    setBusy(true);
    setError(null);
    try {
      await api(`/api/groups/${id}`, "DELETE");
      flashNext({ text: `Deleted ${group?.name ?? "the group"}.`, kind: "info" });
      navigate("/groups");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : OFFLINE);
      setConfirmingDelete(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <FormPage>
      <p className="eyebrow">Captain workspace</p>
      <h1>{editing ? "Edit group." : "Create a group."}</h1>
      <p>
        {editing
          ? "Changing the keyword only affects new sign-ups. Households already in the group stay in it."
          : "A group is one street or neighbourhood. You'll be its captain."}
      </p>
      <form className="form" onSubmit={handleSubmit} noValidate aria-busy={!loaded}>
        <FormError message={error} />
        <Field id="name" label="Group name" required autoFocus disabled={!loaded} maxLength={120}
          placeholder="Maple Street" value={name} onChange={(e) => setName(e.target.value)} errors={errors.name} />
        <Field id="joinKeyword" label="Join keyword" required disabled={!loaded} maxLength={20}
          autoCapitalize="characters" autoComplete="off" spellCheck={false} placeholder="MAPLE"
          value={joinKeyword} onChange={(e) => setJoinKeyword(e.target.value.toUpperCase())}
          errors={errors.joinKeyword}
          help="Residents text this word to join. 3 to 20 letters or numbers, no spaces." />
        <button type="submit" className="button primary" disabled={busy || !loaded}>
          {busy && !confirmingDelete ? "Saving…" : editing ? "Save changes" : "Create group"}
        </button>
      </form>

      {editing && loaded && <SubCaptains groupId={id} />}

      {editing && loaded && (
        <section className="danger-zone" aria-labelledby="delete-heading">
          <h2 id="delete-heading">Delete this group</h2>
          {group?.checkInActive ? (
            <p className="muted">A check-in is running. End it with All clear before deleting this group.</p>
          ) : confirmingDelete ? (
            <>
              <p>
                This removes {group?.name} and all {group?.householdCount ?? 0} of its households for good. Are you sure?
              </p>
              <div className="actions">
                <button type="button" className="button danger" onClick={handleDelete} disabled={busy}>
                  {busy ? "Deleting…" : "Yes, delete it"}
                </button>
                <button type="button" className="button outline" onClick={() => setConfirmingDelete(false)} disabled={busy}>
                  Cancel
                </button>
              </div>
            </>
          ) : (
            <>
              <p className="muted">This also removes its households and their phone numbers.</p>
              <button type="button" className="button outline" onClick={() => setConfirmingDelete(true)}>
                Delete group
              </button>
            </>
          )}
        </section>
      )}

      <p className="form-alt">
        <Link to="/groups">Back to your groups</Link>
      </p>
    </FormPage>
  );
}
