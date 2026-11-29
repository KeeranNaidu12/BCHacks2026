import { FormEvent, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { api, ApiError, FieldErrors, safeNext, User } from "../api";
import { useAuth } from "../auth";
import Field from "../components/Field";
import FormError from "../components/FormError";
import FormPage from "../components/FormPage";
import { useTitle } from "../useTitle";

export default function Login() {
  useTitle("Welcome back.");
  const { setUser } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setErrors({});
    setError(null);
    try {
      const data = await api<{ user: User }>("/api/login", "POST", { email, password, remember });
      setUser(data.user);
      navigate(safeNext(searchParams.get("next") ?? "/groups"));
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors(err.fieldErrors);
        setError(err.status === 401 ? err.message : null);
      } else {
        setError("Couldn't reach Roll Call. Check your connection and try again.");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <FormPage>
      <p className="eyebrow">Community first</p>
      <h1>Welcome back.</h1>
      <p>Sign in to your neighbourhood captain account.</p>
      <form className="form" onSubmit={handleSubmit} noValidate>
        <FormError message={error} />
        <Field id="email" label="Email address" type="email" autoComplete="email" required autoFocus
          value={email} onChange={(e) => setEmail(e.target.value)} errors={errors.email} />
        <Field id="password" label="Password" type="password" autoComplete="current-password" required
          value={password} onChange={(e) => setPassword(e.target.value)} errors={errors.password} />
        <label className="check">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> Keep me
          logged in on this device
        </label>
        <button type="submit" className="button primary" disabled={busy}>
          {busy ? "Logging in…" : "Log in"}
        </button>
      </form>
      <p className="form-alt">
        New to Roll Call? <Link to="/signup">Create an account</Link>
      </p>
    </FormPage>
  );
}
