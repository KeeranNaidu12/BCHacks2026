import { Link } from "react-router-dom";

import { useTitle } from "../useTitle";

export default function Privacy() {
  useTitle("Privacy");
  return (
    <main className="wrap privacy">
      <p className="eyebrow">Community first</p>
      <h1>Privacy and trust.</h1>
      <p>
        This describes what Roll Call does today. It isn't the final privacy notice, which the team will publish before
        launch.
      </p>

      <h2>When you join a group</h2>
      <p>
        We store your address, phone numbers, the needs you tick and any notes. Phone numbers are encrypted. Only your
        group's captain can see your details. Other residents and other captains can't.
      </p>
      <p>
        To put your home on your captain's map, your address is sent to the BC Address Geocoder, a service run by the
        Government of British Columbia. Your phone number and needs are not sent.
      </p>

      <h2>Texts</h2>
      <p>
        You only get texts during a check-in your captain starts, plus reminders if you haven't replied. Reply STOP to any
        Roll Call text to stop getting them.
      </p>

      <h2>Leaving</h2>
      <p>Ask your captain to remove your household. This deletes your address and phone numbers from the group.</p>

      <Link className="button outline" to="/">
        Return home
      </Link>
    </main>
  );
}
