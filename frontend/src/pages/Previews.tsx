// Design previews from the original templates. They show layout only:
// no data is loaded or submitted until the matching backend routes exist.
import { FormEvent, ReactNode, useState } from "react";
import { Link } from "react-router-dom";

import FormPage from "../components/FormPage";
import { useTitle } from "../useTitle";

const PREVIEW_ONLY = "Preview only — the Flask backend is not connected.";

function PreviewForm({ children, submitLabel }: { children: ReactNode; submitLabel: string }) {
  const [submitted, setSubmitted] = useState(false);
  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setSubmitted(true);
  }
  return (
    <form className="preview-form" onSubmit={handleSubmit}>
      {children}
      <button type="submit" className="button primary">
        {submitLabel}
      </button>
      {submitted && (
        <p className="form-feedback" role="status">
          {PREVIEW_ONLY}
        </p>
      )}
    </form>
  );
}

export function PreviewJoin() {
  useTitle("Join your neighbourhood.");
  return (
    <FormPage>
      <p className="eyebrow">Community first</p>
      <h1>Join your neighbourhood.</h1>
      <p>Enter the group keyword shared by your street captain.</p>
      <p className="preview-note">Design preview — use sample details only. No information is submitted.</p>
      <PreviewForm submitLabel="Join group">
        <label htmlFor="keyword">Group keyword</label>
        <input id="keyword" required placeholder="Your captain’s group keyword" />
        <label htmlFor="address">Address</label>
        <input id="address" autoComplete="street-address" required />
        <label htmlFor="phone">Phone number</label>
        <input id="phone" type="tel" autoComplete="tel" required />
        <fieldset>
          <legend>Optional assistance needs</legend>
          {["Mobility assistance", "No vehicle", "Pets", "Medical equipment"].map((need) => (
            <label className="check" key={need}>
              <input type="checkbox" /> {need}
            </label>
          ))}
        </fieldset>
        <label className="check">
          <input type="checkbox" required /> I agree to receive check-in texts from my neighbourhood group.
        </label>
      </PreviewForm>
      <p className="form-alt">
        <Link to="/privacy">Read our privacy information</Link>
      </p>
    </FormPage>
  );
}

export function PreviewGroups() {
  useTitle("Neighbourhoods");
  return (
    <main className="wrap workspace">
      <p className="eyebrow">Community first</p>
      <h1>Your neighbourhoods.</h1>
      <p className="preview-note">Design preview — no account or database connection.</p>
      <Link className="button primary" to="/preview/groups/create">
        Create a neighbourhood
      </Link>
      <section className="panel">
        <h2>Your groups</h2>
        <p>No group data connected.</p>
        <Link to="/preview/dashboard">View dashboard layout</Link>
      </section>
    </main>
  );
}

export function PreviewCreateGroup() {
  useTitle("Create a neighbourhood");
  return (
    <main className="form-panel">
      <p className="eyebrow">Community first</p>
      <h1>Create a neighbourhood.</h1>
      <p className="preview-note">Preview only. Use sample details.</p>
      <PreviewForm submitLabel="Create group">
        <label htmlFor="group">Neighbourhood name</label>
        <input id="group" required />
        <label htmlFor="keyword">Join keyword</label>
        <input id="keyword" required />
      </PreviewForm>
    </main>
  );
}

export function PreviewHouseholds() {
  useTitle("Households");
  return (
    <main className="wrap workspace">
      <p className="eyebrow">Community first</p>
      <h1>Households.</h1>
      <p className="preview-note">Design preview — no household data connected.</p>
      <section className="panel">
        <h2>Household directory</h2>
        <p>Registered households will appear here when the backend is connected.</p>
      </section>
      <Link className="button outline" to="/preview/join">
        Preview join form
      </Link>
    </main>
  );
}

const STATUSES = ["SAFE", "HELP", "NO REPLY", "AWAY", "UNCLEAR"];

export function PreviewDashboard() {
  useTitle("Dashboard");
  return (
    <main className="wrap workspace">
      <p className="eyebrow">Community first</p>
      <h1>Your neighbourhood.</h1>
      <p className="preview-note">Design preview — no live event, no SMS, no real household data.</p>
      <div className="actions">
        <Link className="button outline" to="/preview/groups">
          Groups
        </Link>
        <Link className="button outline" to="/preview/households">
          Households
        </Link>
        <button type="button" className="button primary" disabled>
          Start check-in
        </button>
      </div>
      <section className="metrics" aria-label="Household statuses">
        {STATUSES.map((status) => (
          <div className="panel" key={status}>
            <strong>{status}</strong>
            <p className="metric">—</p>
          </div>
        ))}
      </section>
      <div className="dashboard-grid">
        <section className="panel">
          <h2>Neighbourhood map</h2>
          <div className="map" aria-label="Illustrative map area">
            <p>Map preview — no live locations or evacuation boundaries.</p>
          </div>
          <p className="muted">Follow official evacuation instructions.</p>
        </section>
        <section className="panel">
          <h2>Priority households</h2>
          <p className="muted">No live check-in data connected.</p>
        </section>
      </div>
    </main>
  );
}
