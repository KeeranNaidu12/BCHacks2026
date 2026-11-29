// Who can see captain pages, and where everyone else is sent.
import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { loggedIn, loggedOut, mockApi, renderPage } from "../test/render";
import { GuestOnly, RequireAuth } from "./RouteGuards";

describe("RequireAuth", () => {
  it("sends logged-out visitors to log in, and back to the page afterwards", async () => {
    mockApi(loggedOut);
    renderPage(<RequireAuth><p>Dashboard</p></RequireAuth>, { path: "/groups/3/dashboard" });

    expect(await screen.findByTestId("location")).toHaveTextContent("/login?next=%2Fgroups%2F3%2Fdashboard");
    expect(screen.queryByText("Dashboard")).not.toBeInTheDocument();
  });

  it("shows the page to a logged-in captain", async () => {
    mockApi(loggedIn);
    renderPage(<RequireAuth><p>Dashboard</p></RequireAuth>, { path: "/groups/3/dashboard" });

    expect(await screen.findByText("Dashboard")).toBeInTheDocument();
  });
});

describe("GuestOnly", () => {
  it("sends captains who are already logged in away from the login page", async () => {
    mockApi(loggedIn);
    renderPage(<GuestOnly><p>Login form</p></GuestOnly>, { path: "/login" });

    expect(await screen.findByTestId("location")).toHaveTextContent(/^\/$/);
  });
});
