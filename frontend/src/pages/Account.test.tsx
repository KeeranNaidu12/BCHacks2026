// The captain's profile: their alert phone number must be easy to keep up to date.
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ApiError } from "../api";
import { loggedIn, mockApi, renderPage } from "../test/render";
import Account from "./Account";

const account = { user: { id: 1, name: "Sam Captain", email: "sam@example.com" }, phone: "+12505550199" };

describe("Account page", () => {
  it("loads the profile and saves a new phone number", async () => {
    const api = mockApi({ ...loggedIn, "/api/account": account, "PUT /api/account": { ...account, phone: "+12505550188" } });
    renderPage(<Account />, { path: "/account" });
    const user = userEvent.setup();

    const phone = await screen.findByDisplayValue("+12505550199");
    expect(await screen.findByText("sam@example.com")).toBeInTheDocument();
    await user.clear(phone);
    await user.type(phone, "250-555-0188");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Profile updated.");
    expect(api).toHaveBeenCalledWith("/api/account", "PUT", { name: "Sam Captain", phone: "250-555-0188" });
    expect(screen.getByDisplayValue("+12505550188")).toBeInTheDocument();
  });

  it("shows a phone problem under the field", async () => {
    mockApi({ ...loggedIn, "/api/account": account, "PUT /api/account": new ApiError(400, { errors: { phone: ["Enter a mobile number."] } }) });
    renderPage(<Account />, { path: "/account" });

    await screen.findByDisplayValue("+12505550199");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByText("Enter a mobile number.")).toBeInTheDocument();
  });

  it("says when the server can't be reached", async () => {
    mockApi({ ...loggedIn, "/api/account": account, "PUT /api/account": new TypeError("Failed to fetch") });
    renderPage(<Account />, { path: "/account" });

    await screen.findByDisplayValue("+12505550199");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't reach FireWatch");
  });

  it("says so when the profile can't be loaded", async () => {
    mockApi({ ...loggedIn, "/api/account": new TypeError("Failed to fetch") });
    renderPage(<Account />, { path: "/account" });

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load your profile");
  });
});
