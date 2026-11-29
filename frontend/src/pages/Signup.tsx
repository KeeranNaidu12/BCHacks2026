import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api, ApiError, FieldErrors, User } from "../api";
import { useAuth } from "../auth";
import Field from "../components/Field";
import FormError from "../components/FormError";
import FormPage from "../components/FormPage";
import { useFlash } from "../flash";
import { useTitle } from "../useTitle";

const EMPTY = { name: "", email: "", phone: "", password: "" };

export default function Signup() {
  useTitle("Bring your neighbours together.");
  const { setUser } = useAuth();
  const { flashNext } = useFlash();
  const navigate = useNavigate();
  const [values, setValues] = useState(EMPTY);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const set = (field: keyof typeof EMPTY) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [field]: event.target.value }));

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    setError(null);
    try {
      const data = await api<{ user: User }>("/api/signup", "POST", values);
      setUser(data.user);
      flashNext({ text: "Your captain account is ready. Create your first group to get started.", kind: "info" });
      navigate("/groups");
    } catch (err) {
      if (err instanceof ApiError) setErrors(err.fieldErrors);
      else setError("Couldn't reach Roll Call. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <FormPage>
      <p className="eyebrow">Community first</p>
      <h1>Bring your neighbours together.</h1>
      <p>Create a captain account to start a neighbourhood group.</p>
      <form className="form" onSubmit={handleSubmit} noValidate>
        <FormError message={error} />
        <Field id="name" label="Your name" autoComplete="name" required autoFocus
          value={values.name} onChange={set("name")} errors={errors.name} />
        <Field id="email" label="Email address" type="email" autoComplete="email" required
          value={values.email} onChange={set("email")} errors={errors.email} />
        <Field id="phone" label="Mobile phone number" type="tel" autoComplete="tel" required placeholder="250-555-0123"
          value={values.phone} onChange={set("phone")} errors={errors.phone}
          help="We text this number if your neighbours need you during a check-in." />
        <Field id="password" label="Create a password" type="password" autoComplete="new-password" required
          value={values.password} onChange={set("password")} errors={errors.password} help="At least 10 characters." />
        <button type="submit" className="button primary" disabled={busy}>
          {busy ? "Creating account…" : "Create account"}
        </button>
      </form>
      <p className="form-alt">
        Already have an account? <Link to="/login">Log in</Link>
      </p>
    </FormPage>
  );
}
