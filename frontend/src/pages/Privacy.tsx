import { Link } from "react-router-dom";

import { useTitle } from "../useTitle";

export default function Privacy() {
  useTitle("Privacy");
  return (
    <main className="wrap privacy">
      <p className="eyebrow">Community first</p>
      <h1>Privacy and trust.</h1>
      <p>
        This describes what FireWatch does today. It isn't the final privacy notice, which the team will publish before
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
        FireWatch text to stop getting them.
      </p>
      <p>
        Texts are sent and received through Twilio, a text-messaging service. Twilio needs your phone number and the
        message to deliver it.
      </p>

      <h2>Your replies</h2>
      <p>
        If a reply isn't a simple SAFE, HELP or AWAY, its text is read by an AI service, Groq, to work out what it means.
        Only the words of your reply are sent: never your name, phone number or address. Groq is set not to keep your
        message after answering (zero data retention). The AI can never mark someone safe who asked for help, and your
        captain always sees your original message.
      </p>

      <h2>After a check-in</h2>
      <p>
        When your captain ends a check-in with All clear, the replies, texts and statuses from that check-in are deleted
        72 hours later. Your household stays in the group until you or your captain remove it.
      </p>

      <h2>Leaving</h2>
      <p>Ask your captain to remove your household. This deletes your address and phone numbers from the group.</p>

      <Link className="button outline" to="/">
        Return home
      </Link>
    </main>
  );
}
