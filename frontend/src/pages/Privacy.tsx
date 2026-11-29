import { Link } from "react-router-dom";

import { useTitle } from "../useTitle";

export default function Privacy() {
  useTitle("Privacy");
  return (
    <main className="wrap privacy">
      <p className="eyebrow">Community first</p>
      <h1>Privacy and trust.</h1>
      <p>This is a frontend design preview. It does not store or send the information you enter.</p>
      <h2>Before launch</h2>
      <p>
        The team will publish its final privacy notice explaining consent, SMS messaging, access to household
        information, data retention and how to opt out.
      </p>
      <Link className="button outline" to="/">
        Return home
      </Link>
    </main>
  );
}
