import { useRef, useState, type FormEvent } from "react";
import { api } from "../api";

type LngLat = [number, number];
export type TrainingResult = {
  start: LngLat;
  destination: LngLat;
  ignitions: LngLat[];
  durationMinutes: number;
  route: { type: "LineString"; coordinates: LngLat[] } | null;
  travelMinutes: number | null;
  fireCells: { arrivalMinute: number; geometry: { type: "Polygon"; coordinates: LngLat[][] } }[];
};

export default function TrainingReplay({ endpoint, onResult }: {
  endpoint: string;
  onResult: (result: TrainingResult | null) => void;
}) {
  const [open, setOpen] = useState(false);
  const [start, setStart] = useState<LngLat | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const request = useRef(0);

  function toggle() {
    setOpen(!open);
    if (!open) return;
    request.current++;
    setStart(null);
    setBusy(false);
    setError("");
    onResult(null);
  }

  function locate() {
    setStart(null);
    onResult(null);
    setError("");
    if (!navigator.geolocation) {
      setError("Device location is unavailable in this browser. Open FireWatch over HTTPS and try again.");
      return;
    }
    setBusy(true);
    const attempt = ++request.current;
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        if (attempt !== request.current) return;
        setStart([coords.longitude, coords.latitude]);
        setBusy(false);
      },
      () => {
        if (attempt !== request.current) return;
        setError("Could not get your current location. Check your browser's location permission and try again.");
        setBusy(false);
      },
      { maximumAge: 0, timeout: 10_000 },
    );
  }

  async function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!start || busy) return;
    const form = new FormData(event.currentTarget);
    const destination: LngLat = [Number(form.get("longitude")), Number(form.get("latitude"))];
    const attempt = ++request.current;
    setBusy(true);
    setError("");
    onResult(null);
    try {
      const result = await api<TrainingResult>(endpoint, "POST", { start, destination });
      if (attempt === request.current) onResult(result);
    } catch (err) {
      if (attempt === request.current) setError(err instanceof Error ? err.message : "Training replay could not run.");
    } finally {
      if (attempt === request.current) setBusy(false);
    }
  }

  return <section className="cm-training">
    <button type="button" className="button outline" aria-expanded={open} onClick={toggle}>Training replay</button>
    {open && <form className="cm-training-form" onSubmit={run} onChange={() => onResult(null)}>
      <p className="cm-caption">Training only: fictional fires and grid routes, not official fire data or evacuation directions.</p>
      <p className="cm-caption">Your current location is sent to FireWatch only when you run the replay. It is not saved by this feature.</p>
      <div className="cm-map-controls">
        <button type="button" className="button outline" disabled={busy} onClick={locate}>Use my location</button>
        {start && <span className="cm-caption">Current location: {start[1].toFixed(5)}, {start[0].toFixed(5)}</span>}
      </div>
      <fieldset disabled={busy}>
        <legend>Designated evacuation spot</legend>
        <p className="cm-caption">Enter coordinates for the spot designated for your drill, within 10 km.</p>
        <label>Latitude <input name="latitude" type="number" step="any" required /></label>
        <label>Longitude <input name="longitude" type="number" step="any" required /></label>
      </fieldset>
      <button className="button" disabled={!start || busy}>Run simulation</button>
      {busy && <p role="status">Working…</p>}
      {error && <p role="alert" className="cm-warning">{error}</p>}
    </form>}
  </section>;
}
