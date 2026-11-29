// Design previews from the original templates. They show layout only:
// no data is loaded or submitted until the matching backend routes exist.
import { Link } from "react-router-dom";

import { useTitle } from "../useTitle";

const STATUSES = ["SAFE", "HELP", "NO REPLY", "AWAY", "UNCLEAR"];

export function PreviewDashboard() {
  useTitle("Dashboard");
  return (
    <main className="wrap workspace">
      <p className="eyebrow">Community first</p>
      <h1>Your neighbourhood.</h1>
      <p className="preview-note">Design preview — no live event, no SMS, no real household data.</p>
      <div className="actions">
        <Link className="button outline" to="/groups">
          Groups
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
