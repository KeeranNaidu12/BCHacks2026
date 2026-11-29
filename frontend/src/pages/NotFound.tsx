import { Link } from "react-router-dom";

import { useTitle } from "../useTitle";

export default function NotFound() {
  useTitle("Page not found");
  return (
    <main className="wrap workspace">
      <h1>Page not found.</h1>
      <p>That page doesn't exist. Check the address, or go back home.</p>
      <Link className="button outline" to="/">
        Return home
      </Link>
    </main>
  );
}
