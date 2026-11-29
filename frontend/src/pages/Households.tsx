import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api, ApiError, Household } from "../api";
import FormError from "../components/FormError";
import { NEEDS } from "../needs";
import { useTitle } from "../useTitle";

type HouseholdList = { group: { id: number; name: string; role?: "captain" | "subcaptain" }; households: Household[] };

/** A captain's list of the households in one group, with phone numbers to call. */
export default function Households() {
  const { groupId } = useParams();
  const [data, setData] = useState<HouseholdList | null>(null);
  const [error, setError] = useState<string | null>(null);
  useTitle(data ? `${data.group.name} households` : "Households");

  useEffect(() => {
    api<HouseholdList>(`/api/groups/${groupId}/households`)
      .then(setData)
      .catch((err) =>
        setError(
          err instanceof ApiError && err.status === 404
            ? "That group doesn't exist, or it isn't one of yours."
            : "Couldn't load households. Refresh the page to try again.",
        ),
      );
  }, [groupId]);

  const notOnMap = data?.households.filter((h) => h.lat === null).length ?? 0;

  return (
    <main className="wrap workspace" aria-busy={data === null && !error}>
      <p className="eyebrow">
        <Link to="/groups">Your groups</Link> / {data?.group.name ?? "…"}
      </p>
      <h1>Households.</h1>
      <FormError message={error} />

      {data && (
        <>
          {data.group.role === "subcaptain" && (
            <p className="flash flash-info">You're a sub-captain: you can see and call households, but only the captain can edit them.</p>
          )}
          <p className="muted">
            {data.households.length === 1 ? "1 household has" : `${data.households.length} households have`} joined.
            {notOnMap > 0 && ` ${notOnMap} couldn't be placed on the map: check their address.`}
          </p>

          {data.households.length === 0 ? (
            <section className="panel">
              <h2>No one has joined yet</h2>
              <p className="muted">Share your group's keyword or join link with your neighbours from the groups page.</p>
            </section>
          ) : (
            <ul className="group-list">
              {data.households.map((household) => (
                <li key={household.id} className="panel group-card">
                  <div>
                    <h2>{household.address}</h2>
                    <p className="muted">
                      {household.phone && <a href={`tel:${household.phone}`}>{household.phone}</a>}
                      {household.backupPhone && (
                        <> · backup <a href={`tel:${household.backupPhone}`}>{household.backupPhone}</a></>
                      )}
                    </p>
                    <p className="tags">
                      {NEEDS.filter(({ key }) => household[key]).map(({ key, short }) => (
                        <span key={key} className="tag">{short}</span>
                      ))}
                      {household.lat === null && <span className="tag tag-warn">Not on map</span>}
                      {household.optedOut && <span className="tag tag-warn">Opted out of texts</span>}
                    </p>
                    {household.notes && <p className="household-notes">{household.notes}</p>}
                  </div>
                  {data.group.role !== "subcaptain" && (
                    <Link className="button outline" to={`/households/${household.id}/edit`}
                      aria-label={`Edit ${household.address}`}>
                      Edit
                    </Link>
                  )}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </main>
  );
}
