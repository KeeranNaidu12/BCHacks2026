// The captain manages sub-captains from the group's settings page.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api";
import GroupForm from "../pages/GroupForm";
import { loggedIn, mockApi, renderPage } from "../test/render";

const oak = { id: 4, name: "Oak Avenue", joinKeyword: "OAK", householdCount: 2, checkInActive: false, createdAt: "", role: "captain" };
const pat = { userId: 7, name: "Pat Helper", email: "pat@example.com", addedAt: "" };
const base = "/api/groups/4/subcaptains";

function renderSettings() {
  return renderPage(<GroupForm />, { path: "/groups/4/edit", route: "/groups/:id/edit" });
}

function section() {
  return screen.getByRole("heading", { name: "Sub-captains" }).closest("section") as HTMLElement;
}

describe("Sub-captains on the group settings page", () => {
  beforeEach(() => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
  });

  it("lists the group's sub-captains", async () => {
    mockApi({ ...loggedIn, "/api/groups/4": { group: oak }, [base]: { subCaptains: [pat] } });
    renderSettings();

    expect(await screen.findByText("Pat Helper")).toBeInTheDocument();
    expect(section()).toHaveTextContent("pat@example.com");
    expect(section()).toHaveTextContent("get the same alert texts as you");
  });

  it("says when there are none yet", async () => {
    mockApi({ ...loggedIn, "/api/groups/4": { group: oak }, [base]: { subCaptains: [] } });
    renderSettings();

    expect(await screen.findByText("No sub-captains yet.")).toBeInTheDocument();
  });

  it("adds a sub-captain by email", async () => {
    const api = mockApi({ ...loggedIn, "/api/groups/4": { group: oak }, [base]: { subCaptains: [] }, [`POST ${base}`]: { subCaptain: pat } });
    renderSettings();
    const user = userEvent.setup();

    expect(await screen.findByRole("button", { name: "Add sub-captain" })).toBeDisabled(); // nothing typed yet
    await user.type(screen.getByLabelText("Add a sub-captain by email"), "pat@example.com");
    await user.click(screen.getByRole("button", { name: "Add sub-captain" }));

    expect(api).toHaveBeenCalledWith(base, "POST", { email: "pat@example.com" });
    expect(await screen.findByRole("status")).toHaveTextContent("Added Pat Helper");
    expect(within(section()).getByText("Pat Helper")).toBeInTheDocument();
    expect(screen.getByLabelText("Add a sub-captain by email")).toHaveValue("");
  });

  it("explains why someone can't be added", async () => {
    mockApi({
      ...loggedIn, "/api/groups/4": { group: oak }, [base]: { subCaptains: [] },
      [`POST ${base}`]: new ApiError(400, { errors: { email: ["No FireWatch captain has that email. Ask them to sign up first, then add them."] } }),
    });
    renderSettings();
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("Add a sub-captain by email"), "nobody@example.com");
    await user.click(screen.getByRole("button", { name: "Add sub-captain" }));

    expect(await screen.findByText(/Ask them to sign up first/)).toBeInTheDocument();
    expect(screen.getByLabelText("Add a sub-captain by email")).toHaveAttribute("aria-invalid", "true");
  });

  it("says when the server can't be reached", async () => {
    mockApi({ ...loggedIn, "/api/groups/4": { group: oak }, [base]: { subCaptains: [] }, [`POST ${base}`]: new TypeError("offline") });
    renderSettings();
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("Add a sub-captain by email"), "pat@example.com");
    await user.click(screen.getByRole("button", { name: "Add sub-captain" }));

    expect(await within(section()).findByRole("alert")).toHaveTextContent("Couldn't reach FireWatch");
  });

  it("removes a sub-captain after confirming", async () => {
    const api = mockApi({ ...loggedIn, "/api/groups/4": { group: oak }, [base]: { subCaptains: [pat] }, [`DELETE ${base}/7`]: undefined });
    renderSettings();

    await userEvent.click(await screen.findByRole("button", { name: "Remove Pat Helper" }));

    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining("stop seeing this group and getting its alerts"));
    expect(api).toHaveBeenCalledWith(`${base}/7`, "DELETE");
    expect(await screen.findByText("No sub-captains yet.")).toBeInTheDocument();
  });

  it("keeps them if the captain cancels", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const api = mockApi({ ...loggedIn, "/api/groups/4": { group: oak }, [base]: { subCaptains: [pat] } });
    renderSettings();

    await userEvent.click(await screen.findByRole("button", { name: "Remove Pat Helper" }));

    expect(api).not.toHaveBeenCalledWith(`${base}/7`, "DELETE");
    expect(screen.getByText("Pat Helper")).toBeInTheDocument();
  });

  it("shows the server's reason if removing fails", async () => {
    mockApi({ ...loggedIn, "/api/groups/4": { group: oak }, [base]: { subCaptains: [pat] }, [`DELETE ${base}/7`]: new ApiError(404, { error: "Not found." }) });
    renderSettings();

    await userEvent.click(await screen.findByRole("button", { name: "Remove Pat Helper" }));

    expect(await within(section()).findByRole("alert")).toHaveTextContent("Not found.");
  });

  it("says so when the list can't be loaded", async () => {
    mockApi({ ...loggedIn, "/api/groups/4": { group: oak }, [base]: new TypeError("offline") });
    renderSettings();

    expect(await screen.findByText(/Couldn't load the sub-captains/)).toBeInTheDocument();
  });

  it("isn't shown when creating a new group", async () => {
    mockApi(loggedIn);
    renderPage(<GroupForm />, { path: "/groups/new" });

    expect(await screen.findByRole("heading", { name: "Create a group." })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Sub-captains" })).not.toBeInTheDocument();
  });
});
