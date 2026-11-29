// The captain dashboard: what the captain sees during a check-in and the actions they can take.
import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api";
import { loggedIn, mockApi, renderPage } from "../test/render";
import CaptainMap from "./CaptainMap";

// jsdom has no PointerEvent. A MouseEvent with a pointerId is all the map's drag code reads.
if (!("PointerEvent" in window)) {
  class PointerEvent extends MouseEvent {
    pointerId: number;
    constructor(type: string, init: PointerEventInit = {}) {
      super(type, init);
      this.pointerId = init.pointerId ?? 0;
    }
  }
  Object.assign(window, { PointerEvent });
}

const counts = { SAFE: 1, HELP: 1, NO_REPLY: 0, AWAY: 0, UNCLEAR: 0, NOT_CHECKED_IN: 0 };
const help = {
  id: 1, address: "102 Demo St, Kelowna", lat: null, lng: null, status: "HELP", checkinId: 11,
  reply: "not sure if we should leave, smoke is getting thick", parsedBy: "ai", needs: ["Mobility assistance"], priority: true,
};
const safe = {
  id: 2, address: "101 Demo St, Kelowna", lat: null, lng: null, status: "SAFE", checkinId: 12,
  reply: "SAFE", parsedBy: "keyword", needs: [], priority: false,
};
const activeCheckIn = {
  group: { id: 3, name: "Maple Street" }, center: null, households: [help, safe], counts, orderPolygon: null,
  event: { id: 7, source: "manual", startedAt: "2026-11-29T10:00:00Z" },
  flags: [{ id: 1, kind: "pet_left_behind", text: "dog still in the house", reportedBy: "101 Demo St, Kelowna" }],
};
const noCheckIn = { ...activeCheckIn, event: null, flags: [], households: [{ ...safe, status: "NOT_CHECKED_IN", checkinId: null, reply: null }] };
const fires = { state: "no_location", fires: [], fetchedAt: null };

function renderDashboard() {
  return renderPage(<CaptainMap />, { path: "/groups/3/dashboard", route: "/groups/:id/dashboard" });
}

/** The list row for one household. */
async function row(address: string) {
  return (await screen.findByRole("button", { name: address })).closest("li") as HTMLElement;
}

describe("Captain map training replay", () => {
  const endpoint = "/api/groups/3/map/training";
  const start = [-121.443, 52.923];
  const destination = [-121.429, 52.923];
  const geometry = { type: "Polygon", coordinates: [[
    [-121.453, 52.921], [-121.452, 52.921], [-121.452, 52.922], [-121.453, 52.921],
  ]] };
  const result = {
    start, destination, ignitions: [[-121.452, 52.922], [-121.45, 52.915], [-121.425, 52.93]],
    durationMinutes: 360, travelMinutes: 15, route: { type: "LineString", coordinates: [start, destination] },
    fireCells: [{ arrivalMinute: 0, geometry }, { arrivalMinute: 30, geometry }],
  };

  function setGeolocation(callback: Geolocation["getCurrentPosition"]) {
    const getCurrentPosition = vi.fn(callback);
    Object.defineProperty(navigator, "geolocation", { configurable: true, value: { getCurrentPosition } });
    return getCurrentPosition;
  }

  async function fillReplay() {
    await userEvent.click(await screen.findByRole("button", { name: "Training replay" }));
    await userEvent.click(screen.getByRole("button", { name: "Use my location" }));
    await userEvent.type(screen.getByRole("spinbutton", { name: "Latitude" }), "52.923");
    await userEvent.type(screen.getByRole("spinbutton", { name: "Longitude" }), "-121.429");
    await userEvent.click(screen.getByRole("button", { name: "Run simulation" }));
  }

  afterEach(() => {
    Reflect.deleteProperty(navigator, "geolocation");
  });

  it("uses opt-in device location and the designated spot, and replays only the training layer", async () => {
    const getLocation = setGeolocation((success) => {
      success({ coords: { longitude: start[0], latitude: start[1] } } as GeolocationPosition);
    });
    const api = mockApi({
      ...loggedIn, "/api/groups/3/map": activeCheckIn, "/api/groups/3/map/fires": fires,
      [`POST ${endpoint}`]: result,
    });
    renderDashboard();
    await screen.findByRole("button", { name: "Training replay" });
    expect(getLocation).not.toHaveBeenCalled();
    await fillReplay();

    expect(api).toHaveBeenCalledWith(endpoint, "POST", { start, destination });
    await screen.findByRole("img", { name: "Training replay overlay" });
    expect(screen.getByLabelText("Simulated grid route")).toBeInTheDocument();
    const spread = screen.getByLabelText("Simulated fire spread");
    expect(spread.getAttribute("d")?.match(/M/g)).toHaveLength(1);
    fireEvent.change(screen.getByRole("slider", { name: /Replay minute/ }), { target: { value: "30" } });
    expect(spread.getAttribute("d")?.match(/M/g)).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Training replay" }));
    expect(screen.queryByRole("img", { name: "Training replay overlay" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Household check-ins" })).toBeInTheDocument();
  });

  it("does not fall back to a fabricated start when location access fails", async () => {
    setGeolocation((_success, failure) => failure?.({ code: 1 } as GeolocationPositionError));
    const api = mockApi({ ...loggedIn, "/api/groups/3/map": activeCheckIn, "/api/groups/3/map/fires": fires });
    renderDashboard();
    await userEvent.click(await screen.findByRole("button", { name: "Training replay" }));
    await userEvent.click(screen.getByRole("button", { name: "Use my location" }));

    expect(screen.getByRole("alert")).toHaveTextContent(/check your browser's location permission/i);
    expect(screen.getByRole("button", { name: "Run simulation" })).toBeDisabled();
    expect(api).not.toHaveBeenCalledWith(endpoint, "POST", expect.anything());
  });

  it("shows fire spread but no route when the planner cannot reach the designated spot", async () => {
    setGeolocation((success) => success({ coords: { longitude: start[0], latitude: start[1] } } as GeolocationPosition));
    mockApi({
      ...loggedIn, "/api/groups/3/map": activeCheckIn, "/api/groups/3/map/fires": fires,
      [`POST ${endpoint}`]: { ...result, route: null, travelMinutes: null },
    });
    renderDashboard();
    await fillReplay();

    expect(await screen.findByText("No modeled route found to the designated spot.")).toBeInTheDocument();
    expect(screen.getByLabelText("Simulated fire spread")).toBeInTheDocument();
    expect(screen.queryByLabelText("Simulated grid route")).not.toBeInTheDocument();
  });
});

describe("Captain dashboard", () => {
  beforeEach(() => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
  });

  it("lists households in the order the server ranks them, with replies and needs", async () => {
    mockApi({ ...loggedIn, "/api/groups/3/map": activeCheckIn, "/api/groups/3/map/fires": fires });
    renderDashboard();

    expect(await screen.findByRole("heading", { name: "Maple Street" })).toBeInTheDocument();
    const addresses = screen.getAllByRole("button", { name: /Demo St/ }).map((b) => b.textContent);
    expect(addresses).toEqual(["102 Demo St, Kelowna", "101 Demo St, Kelowna"]); // HELP first

    const helpRow = await row("102 Demo St, Kelowna");
    expect(helpRow.querySelector(".cm-status")).toHaveTextContent("Need help"); // the status, not the "Need help" button
    expect(within(helpRow).getByText(/Priority · Mobility assistance/)).toBeInTheDocument();
    expect(within(helpRow).getByText(/AI interpreted; review needed/)).toBeInTheDocument();
    expect(within(await row("101 Demo St, Kelowna")).queryByText(/AI interpreted/)).not.toBeInTheDocument();
  });

  it("tells a sub-captain they're helping, and lets them run the check-in", async () => {
    mockApi({
      ...loggedIn, "/api/groups/3/map": { ...activeCheckIn, group: { id: 3, name: "Maple Street", role: "subcaptain" } },
      "/api/groups/3/map/fires": fires,
    });
    renderDashboard();

    expect(await screen.findByText("You're helping as a sub-captain")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "End check-in" })).toBeInTheDocument();
  });

  it("shows warnings the AI picked out of replies", async () => {
    mockApi({ ...loggedIn, "/api/groups/3/map": activeCheckIn, "/api/groups/3/map/fires": fires });
    renderDashboard();

    const box = (await screen.findByRole("heading", { name: "Reported by residents" })).closest("section") as HTMLElement;
    expect(box).toHaveTextContent("Pet left behind: dog still in the house");
    expect(box).toHaveTextContent("from 101 Demo St, Kelowna");
  });

  it("lets the captain correct a status after confirming", async () => {
    const api = mockApi({
      ...loggedIn, "/api/groups/3/map": activeCheckIn, "/api/groups/3/map/fires": fires,
      "POST /api/checkins/11/status": { ok: true },
    });
    renderDashboard();

    await userEvent.click(within(await row("102 Demo St, Kelowna")).getByRole("button", { name: "Safe" }));

    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining("Mark 102 Demo St, Kelowna as Safe"));
    expect(api).toHaveBeenCalledWith("/api/checkins/11/status", "POST", { status: "SAFE" });
  });

  it("does nothing if the captain cancels", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const api = mockApi({ ...loggedIn, "/api/groups/3/map": activeCheckIn, "/api/groups/3/map/fires": fires });
    renderDashboard();

    await userEvent.click(within(await row("102 Demo St, Kelowna")).getByRole("button", { name: "Safe" }));

    expect(api).not.toHaveBeenCalledWith("/api/checkins/11/status", "POST", expect.anything());
  });

  it("starts a check-in, which texts every household", async () => {
    const api = mockApi({
      ...loggedIn, "/api/groups/3/map": noCheckIn, "/api/groups/3/map/fires": fires,
      "POST /api/groups/3/checkin": { id: 7 },
    });
    renderDashboard();

    await userEvent.click(await screen.findByRole("button", { name: "Start check-in" }));

    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining("queues SMS messages"));
    expect(api).toHaveBeenCalledWith("/api/groups/3/checkin", "POST", {});
  });

  it("can't start a check-in with no households", async () => {
    mockApi({ ...loggedIn, "/api/groups/3/map": { ...noCheckIn, households: [] }, "/api/groups/3/map/fires": fires });
    renderDashboard();

    expect(await screen.findByRole("button", { name: "Start check-in" })).toBeDisabled();
    expect(screen.getByText("No households have joined this group.")).toBeInTheDocument();
  });

  it("draws homes and fires on the map, and selecting a home shows its details", async () => {
    const mapped = {
      ...activeCheckIn, center: [49.88, -119.49],
      households: [{ ...help, lat: 49.88, lng: -119.49 }, { ...safe, lat: 49.881, lng: -119.491 }],
      orderPolygon: { type: "Polygon", coordinates: [[[-119.5, 49.87], [-119.48, 49.87], [-119.48, 49.89], [-119.5, 49.87]]] },
    };
    const nearby = {
      state: "available", fetchedAt: "2026-11-29T10:00:00Z",
      fires: [{ id: "K1", number: "K71234", name: "McDougall Creek", status: "Out of control", size: 1200, lat: 49.9, lng: -119.6, distanceKm: 8.4 }],
    };
    mockApi({ ...loggedIn, "/api/groups/3/map": mapped, "/api/groups/3/map/fires": nearby });
    renderDashboard();
    const user = userEvent.setup();

    expect(await screen.findByRole("heading", { name: "McDougall Creek" })).toBeInTheDocument();
    expect(screen.getByText(/8.4 km/)).toBeInTheDocument();
    const marker = screen.getByRole("button", { name: "102 Demo St, Kelowna: Need help" });
    await user.click(marker);
    expect(document.querySelector(".cm-chosen")).toHaveTextContent("102 Demo St, Kelowna");

    for (const name of ["Zoom in", "Zoom out", "Pan west", "Pan east", "Pan north", "Pan south"]) {
      await user.click(screen.getByRole("button", { name }));
    }
    await user.click(screen.getByRole("button", { name: "Nearest fire" }));
    await user.click(screen.getByRole("button", { name: "Homes" }));
    await user.click(screen.getByRole("button", { name: "Hide streets" }));
    expect(screen.getByText(/Coordinate view; streets hidden/)).toBeInTheDocument();
  });

  it("moves the map by dragging, without selecting the home under the pointer", async () => {
    const mapped = {
      ...activeCheckIn, center: [49.88, -119.49],
      households: [{ ...help, lat: 49.88, lng: -119.49 }, { ...safe, lat: 49.881, lng: -119.491 }],
    };
    mockApi({ ...loggedIn, "/api/groups/3/map": mapped, "/api/groups/3/map/fires": fires });
    renderDashboard();

    const marker = await screen.findByRole("button", { name: "102 Demo St, Kelowna: Need help" });
    const map = marker.closest("svg") as SVGSVGElement;
    const before = marker.getAttribute("transform");

    fireEvent.pointerDown(marker, { pointerId: 1, button: 0, clientX: 300, clientY: 200 });
    fireEvent.pointerMove(map, { pointerId: 1, clientX: 302, clientY: 201 });  // a 2 px wobble: still a click, not a drag
    expect(marker.getAttribute("transform")).toBe(before);
    fireEvent.pointerMove(map, { pointerId: 1, clientX: 200, clientY: 150 });
    expect(map).toHaveClass("cm-dragging");
    fireEvent.pointerUp(map, { pointerId: 1, clientX: 200, clientY: 150 });
    fireEvent.click(marker);  // the click a browser sends at the end of the drag

    const [x, y] = (marker.getAttribute("transform") ?? "").match(/-?[\d.]+/g)!.map(Number);
    const [x0, y0] = (before ?? "").match(/-?[\d.]+/g)!.map(Number);
    expect(x - x0).toBeCloseTo(-100, 0);  // the map followed the pointer
    expect(y - y0).toBeCloseTo(-50, 0);
    expect(map).not.toHaveClass("cm-dragging");
    expect(document.querySelector(".cm-chosen")).toBeNull();  // the drag didn't select the home

    fireEvent.click(marker);  // a plain click still selects it
    expect(document.querySelector(".cm-chosen")).toHaveTextContent("102 Demo St, Kelowna");
  });

  it("shows when the check-in started and when each household replied", async () => {
    mockApi({
      ...loggedIn, "/api/groups/3/map": {
        ...activeCheckIn, households: [{ ...safe, repliedAt: "2026-11-29T10:05:00Z" }, help],
      },
      "/api/groups/3/map/fires": fires,
    });
    renderDashboard();

    const started = new Date("2026-11-29T10:00:00Z").toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    const replied = new Date("2026-11-29T10:05:00Z").toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    expect(await screen.findByText(`Check-in active · started ${started}`)).toBeInTheDocument();
    expect(within(await row("101 Demo St, Kelowna")).getByText(`Replied ${replied}`)).toBeInTheDocument();
    expect(within(await row("102 Demo St, Kelowna")).queryByText(/Replied/)).not.toBeInTheDocument();
  });

  it("shows texts that never arrived instead of \"No reply\"", async () => {
    const waiting = { ...safe, status: "NO_REPLY", reply: null, parsedBy: null };
    mockApi({
      ...loggedIn, "/api/groups/3/map": {
        ...activeCheckIn, households: [
          { ...waiting, id: 5, address: "5 Failed St", checkinId: 15, delivery: "failed" },
          { ...waiting, id: 6, address: "6 Stopped St", checkinId: 16, delivery: "skipped" },
          { ...waiting, id: 7, address: "7 Quiet St", checkinId: 17, delivery: "sent" },
        ],
      },
      "/api/groups/3/map/fires": fires,
    });
    renderDashboard();

    const failed = await row("5 Failed St");
    expect(failed.querySelector(".cm-status")).toHaveTextContent("Text failed");
    expect(failed).toHaveTextContent("couldn't be delivered. Call them.");
    const stopped = await row("6 Stopped St");
    expect(stopped.querySelector(".cm-status")).toHaveTextContent("Not texted");
    expect(stopped).toHaveTextContent("opted out of texts");
    expect((await row("7 Quiet St")).querySelector(".cm-status")).toHaveTextContent("No reply"); // delivered, just quiet
  });

  it("shows how far a no-reply has been escalated", async () => {
    const waiting = { ...safe, status: "NO_REPLY", reply: null, parsedBy: null, delivery: "sent" };
    mockApi({
      ...loggedIn, "/api/groups/3/map": {
        ...activeCheckIn, households: [
          { ...waiting, id: 5, address: "5 Reminded St", checkinId: 15, escalation: "reminded" },
          { ...waiting, id: 6, address: "6 Alerted St", checkinId: 16, escalation: "captainAlerted" },
          { ...safe, id: 7, address: "7 Safe St", checkinId: 17, escalation: "captainAlerted" },
        ],
      },
      "/api/groups/3/map/fires": fires,
    });
    renderDashboard();

    expect(await row("5 Reminded St")).toHaveTextContent("Reminder sent");
    expect(await row("6 Alerted St")).toHaveTextContent("you were alerted");
    expect(await row("7 Safe St")).not.toHaveTextContent("you were alerted"); // they've answered since
  });

  it("shows the household's notes when it's selected", async () => {
    mockApi({
      ...loggedIn, "/api/groups/3/map": { ...activeCheckIn, households: [{ ...help, notes: "Use the side door" }, safe] },
      "/api/groups/3/map/fires": fires,
    });
    renderDashboard();

    expect(screen.queryByText("Notes: Use the side door")).not.toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "102 Demo St, Kelowna" }));
    const panel = document.querySelector(".cm-selected") as HTMLElement;
    expect(panel).toHaveTextContent("Notes: Use the side door");
    expect(panel).toHaveTextContent("Reply: not sure if we should leave");
  });

  it("dismisses a resident report after confirming", async () => {
    const api = mockApi({
      ...loggedIn, "/api/groups/3/map": activeCheckIn, "/api/groups/3/map/fires": fires,
      "POST /api/flags/1/resolve": undefined,
    });
    renderDashboard();

    await userEvent.click(await screen.findByRole("button", { name: "Dismiss report: dog still in the house" }));

    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining("Dismiss this report?"));
    expect(api).toHaveBeenCalledWith("/api/flags/1/resolve", "POST", {});
  });

  it("says so when the household data can't be loaded", async () => {
    mockApi({ ...loggedIn, "/api/groups/3/map": new ApiError(404, { error: "Not found." }), "/api/groups/3/map/fires": fires });
    renderDashboard();

    expect(await screen.findByRole("alert")).toHaveTextContent("Household data could not be refreshed");
  });
});
