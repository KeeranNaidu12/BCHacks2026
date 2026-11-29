// The resident sign-up page: keyword from the link, what's sent, and how errors show.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as client from "../api";
import Join from "./Join";

function renderJoin(path = "/join") {
  return render(
    <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Join />
    </MemoryRouter>,
  );
}

async function fillIn(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Home address"), "123 Maple St, Kelowna");
  await user.type(screen.getByLabelText("Mobile phone number"), "250-555-0100");
  await user.click(screen.getByRole("checkbox", { name: /I agree to get check-in texts/ }));
}

describe("Join page", () => {
  beforeEach(() => {
    window.scrollTo = vi.fn() as unknown as typeof window.scrollTo; // jsdom doesn't implement it
  });

  it("fills in the keyword from the join link, in capitals", () => {
    renderJoin("/join?keyword=maple");
    expect(screen.getByLabelText("Group keyword")).toHaveValue("MAPLE");
  });

  it("sends the form and shows the welcome message", async () => {
    const api = vi.spyOn(client, "api").mockResolvedValue({ groupName: "Maple Street", address: "123 Maple St, Kelowna" });
    const user = userEvent.setup();
    renderJoin("/join?keyword=MAPLE");

    await fillIn(user);
    await user.click(screen.getByRole("button", { name: "Join group" }));

    expect(await screen.findByRole("heading", { name: "Welcome to Maple Street." })).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith("/api/join", "POST", expect.objectContaining({
      joinKeyword: "MAPLE", address: "123 Maple St, Kelowna", phone: "250-555-0100", consent: true, hasPets: false,
    }));
  });

  it("shows the server's message under the right field", async () => {
    vi.spyOn(client, "api").mockRejectedValue(
      new client.ApiError(400, { errors: { phone: ["We couldn't sign up this number."] } }),
    );
    const user = userEvent.setup();
    renderJoin("/join?keyword=MAPLE");

    await fillIn(user);
    await user.click(screen.getByRole("button", { name: "Join group" }));

    expect(await screen.findByText("We couldn't sign up this number.")).toBeInTheDocument();
    expect(screen.getByLabelText("Mobile phone number")).toHaveAttribute("aria-invalid", "true");
    expect(screen.queryByRole("heading", { name: /Welcome/ })).not.toBeInTheDocument();
  });

  it("explains a rate limit instead of a vague error", async () => {
    vi.spyOn(client, "api").mockRejectedValue(new client.ApiError(429, { error: "Too many requests" }));
    const user = userEvent.setup();
    renderJoin("/join?keyword=MAPLE");

    await fillIn(user);
    await user.click(screen.getByRole("button", { name: "Join group" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Too many sign-ups from here");
  });

  it("says when the server can't be reached", async () => {
    vi.spyOn(client, "api").mockRejectedValue(new TypeError("Failed to fetch"));
    const user = userEvent.setup();
    renderJoin("/join?keyword=MAPLE");

    await fillIn(user);
    await user.click(screen.getByRole("button", { name: "Join group" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't reach FireWatch");
  });
});
