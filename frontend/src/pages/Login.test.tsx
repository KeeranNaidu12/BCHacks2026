// Captain login: where it goes afterwards, and what a wrong password shows.
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ApiError } from "../api";
import { loggedOut, mockApi, renderPage } from "../test/render";
import Login from "./Login";

const sam = { user: { id: 1, name: "Sam Captain", email: "sam@example.com" } };

async function logIn() {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Email address"), "sam@example.com");
  await user.type(screen.getByLabelText("Password"), "correct horse");
  await user.click(screen.getByRole("button", { name: "Log in" }));
}

describe("Login page", () => {
  it("logs in and goes back to the page the captain wanted", async () => {
    const api = mockApi({ ...loggedOut, "POST /api/login": sam });
    renderPage(<Login />, { path: "/login?next=/groups/3/dashboard" });

    await logIn();

    expect(await screen.findByTestId("location")).toHaveTextContent("/groups/3/dashboard");
    expect(api).toHaveBeenCalledWith("/api/login", "POST", { email: "sam@example.com", password: "correct horse", remember: false });
  });

  it("goes to My groups when there's no page to return to", async () => {
    mockApi({ ...loggedOut, "POST /api/login": sam });
    renderPage(<Login />, { path: "/login" });

    await logIn();

    expect(await screen.findByTestId("location")).toHaveTextContent("/groups");
  });

  it("never follows a link to another website after login", async () => {
    mockApi({ ...loggedOut, "POST /api/login": sam });
    renderPage(<Login />, { path: "/login?next=//evil.example.com" });

    await logIn();

    expect(await screen.findByTestId("location")).toHaveTextContent(/^\/$/);
  });

  it("shows the server's message for a wrong password", async () => {
    mockApi({ ...loggedOut, "POST /api/login": new ApiError(401, { error: "Wrong email or password." }) });
    renderPage(<Login />, { path: "/login" });

    await logIn();

    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong email or password.");
    expect(screen.queryByTestId("location")).not.toBeInTheDocument();
  });
});
