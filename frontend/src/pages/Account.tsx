import { FormEvent, useEffect, useState } from "react";

import { api, ApiError, FieldErrors, User } from "../api";
import { useAuth } from "../auth";
import Field from "../components/Field";
import FormError from "../components/FormError";
import { useTitle } from "../useTitle";

type AccountData = { user: User; phone: string };

export default function Account() {
  useTitle("Your profile");
  const { user, setUser } = useAuth();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<AccountData>("/api/account")
      .then((data) => {
        setName(data.user.name);
        setPhone(data.phone);
        setLoaded(true);
      })
      .catch(() => setError("Couldn't load your profile. Refresh the page to try again."));
  }, []);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    setError(null);
    setSaved(false);
    try {
      const data = await api<AccountData>("/api/account", "PUT", { name, phone });
      setUser(data.user);
      setName(data.user.name);
      setPhone(data.phone);
      setSaved(true);
    } catch (err) {
      if (err instanceof ApiError) setErrors(err.fieldErrors);
      else setError("Couldn't reach FireWatch. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="form-page">
      <section className="form-panel">
        <p className="eyebrow">Captain account</p>
        <h1>Your profile.</h1>
        <p>Your neighbours' check-in alerts go to this phone number, so keep it up to date.</p>
        {saved && (
          <p className="flash flash-info" role="status">
            Profile updated.
          </p>
        )}
        <form className="form" onSubmit={handleSubmit} noValidate aria-busy={!loaded}>
          <FormError message={error} />
          <p className="field-label">Email address</p>
          <p className="field-static">{user?.email}</p>
          <Field id="name" label="Your name" autoComplete="name" required disabled={!loaded}
            value={name} onChange={(e) => setName(e.target.value)} errors={errors.name} />
          <Field id="phone" label="Mobile phone number" type="tel" autoComplete="tel" required disabled={!loaded}
            value={phone} onChange={(e) => setPhone(e.target.value)} errors={errors.phone}
            help="We text this number if your neighbours need you during a check-in." />
          <button type="submit" className="button primary" disabled={busy || !loaded}>
            {busy ? "Saving…" : "Save changes"}
          </button>
        </form>
      </section>
    </main>
  );
}
