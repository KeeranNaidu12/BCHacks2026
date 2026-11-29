import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { api, Group } from "../api";
import { useAuth } from "../auth";
import FormError from "../components/FormError";
import { useTitle } from "../useTitle";

function householdLabel(count: number): string {
  return count === 1 ? "1 household" : `${count} households`;
}

/** The logged-in captain's groups, with links to create and edit them. */
export default function Groups() {
  useTitle("Your groups");
  const [groups, setGroups] = useState<Group[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { user } = useAuth();

  async function stepDown(group: Group) {
    if (!user || !window.confirm(`Stop being a sub-captain of ${group.name}? You'll stop seeing it and getting its alerts.`)) return;
    try {
      await api(`/api/groups/${group.id}/subcaptains/${user.id}`, "DELETE");
      setGroups((current) => (current ?? []).filter((g) => g.id !== group.id));
    } catch {
      setError("Couldn't step down. Try again.");
    }
  }

  useEffect(() => {
    api<{ groups: Group[] }>("/api/groups")
      .then((data) => setGroups(data.groups))
      .catch(() => setError("Couldn't load your groups. Refresh the page to try again."));
  }, []);

  return (
    <main className="wrap workspace" aria-busy={groups === null && !error}>
      <p className="eyebrow">Captain workspace</p>
      <h1>Your groups.</h1>
      <p className="muted">
        Each group is a street or neighbourhood. Share its join link, or its keyword for neighbours to enter at /join.
      </p>
      <div className="actions">
        <Link className="button primary" to="/groups/new">
          Create a group
        </Link>
      </div>
      <FormError message={error} />

      {groups?.length === 0 && (
        <section className="panel">
          <h2>No groups yet</h2>
          <p className="muted">Create your first group, then share its keyword with your neighbours.</p>
        </section>
      )}

      {groups && groups.length > 0 && (
        <ul className="group-list">
          {groups.map((group) => (
            <li key={group.id} className="panel group-card">
              <div>
                <h2>{group.name}</h2>
                <p className="muted">
                  Keyword <strong className="keyword">{group.joinKeyword}</strong> · {householdLabel(group.householdCount)}
                </p>
                {group.role === "subcaptain" && <p className="badge badge-sub">You're a sub-captain</p>}
                {group.checkInActive && <p className="badge">Check-in running</p>}
                <p className="join-link">
                  Share: <code>{`${window.location.origin}/join?keyword=${group.joinKeyword}`}</code>
                </p>
              </div>
              <div className="actions">
                <Link className="button primary" to={`/groups/${group.id}/dashboard`}>Open dashboard</Link>
                <Link className="button primary" to={`/groups/${group.id}/households`}
                  aria-label={`Households in ${group.name}`}>
                  Households
                </Link>
                {group.role === "subcaptain" ? (
                  <button type="button" className="button outline" onClick={() => stepDown(group)}
                    aria-label={`Step down from ${group.name}`}>
                    Step down
                  </button>
                ) : (
                  <Link className="button outline" to={`/groups/${group.id}/edit`} aria-label={`Edit ${group.name}`}>
                    Edit
                  </Link>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
