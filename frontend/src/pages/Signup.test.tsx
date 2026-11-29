// Captain sign-up: success goes to My groups; problems show next to the right field.
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ApiError } from "../api";
import { loggedOut, mockApi, renderPage } from "../test/render";
import Signup from "./Signup";

async function signUp() {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Your name"), "Sam Captain");
  await user.type(screen.getByLabelText("Email address"), "sam@example.com");
  await user.type(screen.getByLabelText("Mobile phone number"), "250-555-0101");
  await user.type(screen.getByLabelText("Create a password"), "a long passphrase");
  await user.click(screen.getByRole("button", { name: /create/i }));
}

describe("Signup page", () => {
  it("creates the account and goes to My groups", async () => {
    const api = mockApi({ ...loggedOut, "POST /api/signup": { user: { id: 1, name: "Sam Captain", email: "sam@example.com" } } });
    renderPage(<Signup />, { path: "/signup" });

    await signUp();

    expect(await screen.findByTestId("location")).toHaveTextContent("/groups");
    expect(api).toHaveBeenCalledWith("/api/signup", "POST", {
      name: "Sam Captain", email: "sam@example.com", phone: "250-555-0101", password: "a long passphrase",
    });
  });

  it("shows each problem under its field", async () => {
    mockApi({
      ...loggedOut,
      "POST /api/signup": new ApiError(400, { errors: { email: ["That email already has an account."] } }),
    });
    renderPage(<Signup />, { path: "/signup" });

    await signUp();

    expect(await screen.findByText("That email already has an account.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email address")).toHaveAttribute("aria-invalid", "true");
  });
});
