// The whole app: routes, the header for logged-in and logged-out visitors, and logging out.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import App from "./App";
import { AuthProvider } from "./auth";
import { FlashProvider } from "./flash";
import { loggedIn, loggedOut, mockApi } from "./test/render";

function renderApp(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AuthProvider>
        <FlashProvider>
          <App />
        </FlashProvider>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("App", () => {
  it("shows the home page with the logo and a log-in link to visitors", async () => {
    mockApi(loggedOut);
    renderApp("/");

    expect(await screen.findByRole("heading", { name: "Take care of your neighbours." })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "FireWatch" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Log in" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "My groups" })).not.toBeInTheDocument();
  });

  it("shows the privacy page", async () => {
    mockApi(loggedOut);
    renderApp("/privacy");

    expect(await screen.findByRole("heading", { name: "Privacy and trust." })).toBeInTheDocument();
    expect(screen.getByText(/through Twilio/)).toBeInTheDocument();
    expect(screen.getByText(/Groq is set not to keep your message/)).toBeInTheDocument();
    expect(screen.getByText(/deleted\s+72 hours later/)).toBeInTheDocument();
  });

  it("shows a not-found page for unknown addresses", async () => {
    mockApi(loggedOut);
    renderApp("/no-such-page");

    expect(await screen.findByRole("heading", { name: "Page not found." })).toBeInTheDocument();
  });

  it("sends old preview links to the real pages", async () => {
    mockApi(loggedOut);
    renderApp("/preview/join");

    expect(await screen.findByRole("heading", { name: "Join your neighbourhood." })).toBeInTheDocument();
  });

  it("still shows the design preview of the dashboard", async () => {
    mockApi(loggedOut);
    renderApp("/preview/dashboard");

    expect(await screen.findByRole("heading", { name: "Your neighbourhood." })).toBeInTheDocument();
  });

  it("shows a captain their groups link and name, and logs them out", async () => {
    const api = mockApi({ ...loggedIn, "/api/groups": { groups: [] }, "POST /api/logout": { ok: true } });
    renderApp("/groups");

    expect(await screen.findByRole("link", { name: "Sam Captain" })).toHaveAttribute("href", "/account");
    expect(screen.getByRole("link", { name: "My groups" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Log out" }));

    expect(await screen.findByRole("status")).toHaveTextContent("You have logged out.");
    expect(screen.getByRole("link", { name: "Log in" })).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith("/api/logout", "POST");
  });
});
