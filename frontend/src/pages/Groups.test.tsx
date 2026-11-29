// The captain's groups list, and creating, editing and deleting a group.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApiError } from "../api";
import { loggedIn, mockApi, renderPage } from "../test/render";
import GroupForm from "./GroupForm";
import Groups from "./Groups";

const maple = { id: 3, name: "Maple Street", joinKeyword: "MAPLE", householdCount: 1, checkInActive: true, createdAt: "" };
const oak = { id: 4, name: "Oak Avenue", joinKeyword: "OAK", householdCount: 2, checkInActive: false, createdAt: "" };

describe("Groups page", () => {
  it("lists each group with its keyword, join link and household count", async () => {
    mockApi({ ...loggedIn, "/api/groups": { groups: [maple, oak] } });
    renderPage(<Groups />, { path: "/groups" });

    const card = (await screen.findByRole("heading", { name: "Maple Street" })).closest("li") as HTMLElement;
    expect(card).toHaveTextContent("Keyword MAPLE · 1 household");
    expect(card).toHaveTextContent("Check-in running");
    expect(card).toHaveTextContent("/join?keyword=MAPLE");
    expect(within(card).getByRole("link", { name: "Open dashboard" })).toHaveAttribute("href", "/groups/3/dashboard");
    expect(screen.getByText(/2 households/)).toBeInTheDocument();
  });

  it("explains what to do when there are no groups", async () => {
    mockApi({ ...loggedIn, "/api/groups": { groups: [] } });
    renderPage(<Groups />, { path: "/groups" });

    expect(await screen.findByRole("heading", { name: "No groups yet" })).toBeInTheDocument();
  });

  it("says so when the groups can't be loaded", async () => {
    mockApi({ ...loggedIn, "/api/groups": new TypeError("Failed to fetch") });
    renderPage(<Groups />, { path: "/groups" });

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load your groups");
  });
});

describe("Create a group", () => {
  it("creates the group with the keyword in capitals and goes back to the list", async () => {
    const api = mockApi({ ...loggedIn, "POST /api/groups": { group: { ...oak } } });
    renderPage(<GroupForm />, { path: "/groups/new" });
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("Group name"), "Oak Avenue");
    await user.type(screen.getByLabelText("Join keyword"), "oak");
    await user.click(screen.getByRole("button", { name: "Create group" }));

    expect(await screen.findByTestId("location")).toHaveTextContent("/groups");
    expect(api).toHaveBeenCalledWith("/api/groups", "POST", { name: "Oak Avenue", joinKeyword: "OAK" });
  });

  it("shows a keyword problem under the keyword field", async () => {
    mockApi({ ...loggedIn, "POST /api/groups": new ApiError(400, { errors: { joinKeyword: ["That keyword is taken."] } }) });
    renderPage(<GroupForm />, { path: "/groups/new" });
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("Group name"), "Oak Avenue");
    await user.type(screen.getByLabelText("Join keyword"), "STOP");
    await user.click(screen.getByRole("button", { name: "Create group" }));

    expect(await screen.findByText("That keyword is taken.")).toBeInTheDocument();
  });

  it("says when the server can't be reached", async () => {
    mockApi({ ...loggedIn, "POST /api/groups": new TypeError("Failed to fetch") });
    renderPage(<GroupForm />, { path: "/groups/new" });

    await userEvent.click(await screen.findByRole("button", { name: "Create group" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't reach FireWatch");
  });
});

describe("Edit a group", () => {
  const editPage = () => renderPage(<GroupForm />, { path: "/groups/4/edit", route: "/groups/:id/edit" });

  it("loads the group, saves changes and goes back to the list", async () => {
    const api = mockApi({ ...loggedIn, "/api/groups/4": { group: oak }, "/api/groups/4/subcaptains": { subCaptains: [] }, "PUT /api/groups/4": { group: { ...oak, name: "Oak Ave" } } });
    editPage();
    const user = userEvent.setup();

    const name = await screen.findByDisplayValue("Oak Avenue");
    await user.clear(name);
    await user.type(name, "Oak Ave");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(await screen.findByTestId("location")).toHaveTextContent("/groups");
    expect(api).toHaveBeenCalledWith("/api/groups/4", "PUT", { name: "Oak Ave", joinKeyword: "OAK" });
  });

  it("deletes the group only after confirming", async () => {
    const api = mockApi({ ...loggedIn, "/api/groups/4": { group: oak }, "/api/groups/4/subcaptains": { subCaptains: [] }, "DELETE /api/groups/4": undefined });
    editPage();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Delete group" }));
    expect(screen.getByText(/removes Oak Avenue and all 2 of its households/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(api).not.toHaveBeenCalledWith("/api/groups/4", "DELETE");

    await user.click(screen.getByRole("button", { name: "Delete group" }));
    await user.click(screen.getByRole("button", { name: "Yes, delete it" }));
    expect(await screen.findByTestId("location")).toHaveTextContent("/groups");
    expect(api).toHaveBeenCalledWith("/api/groups/4", "DELETE");
  });

  it("shows the server's reason when deleting fails", async () => {
    mockApi({ ...loggedIn, "/api/groups/4": { group: oak }, "/api/groups/4/subcaptains": { subCaptains: [] }, "DELETE /api/groups/4": new ApiError(409, { error: "End the check-in first." }) });
    editPage();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Delete group" }));
    await user.click(screen.getByRole("button", { name: "Yes, delete it" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("End the check-in first.");
  });

  it("can't delete a group while a check-in is running", async () => {
    mockApi({ ...loggedIn, "/api/groups/3": { group: maple }, "/api/groups/3/subcaptains": { subCaptains: [] } });
    renderPage(<GroupForm />, { path: "/groups/3/edit", route: "/groups/:id/edit" });

    expect(await screen.findByText(/A check-in is running/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete group" })).not.toBeInTheDocument();
  });

  it("explains when the group isn't the captain's", async () => {
    mockApi({ ...loggedIn, "/api/groups/4": new ApiError(404, { error: "Not found." }) });
    editPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("That group doesn't exist, or it isn't one of yours.");
  });
});


describe("Groups a captain helps run", () => {
  const helping = { ...oak, id: 5, name: "Birch Lane", role: "subcaptain" as const };

  it("shows a sub-captain badge and Step down instead of Edit", async () => {
    mockApi({ ...loggedIn, "/api/groups": { groups: [maple, helping] } });
    renderPage(<Groups />, { path: "/groups" });

    const card = (await screen.findByRole("heading", { name: "Birch Lane" })).closest("li") as HTMLElement;
    expect(card).toHaveTextContent("You're a sub-captain");
    expect(within(card).queryByRole("link", { name: "Edit Birch Lane" })).not.toBeInTheDocument();
    expect(within(card).getByRole("link", { name: "Open dashboard" })).toBeInTheDocument();
    const own = screen.getByRole("heading", { name: "Maple Street" }).closest("li") as HTMLElement;
    expect(own).not.toHaveTextContent("sub-captain");
  });

  it("lets a sub-captain step down after confirming", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const api = mockApi({ ...loggedIn, "/api/groups": { groups: [helping] }, "DELETE /api/groups/5/subcaptains/1": undefined });
    renderPage(<Groups />, { path: "/groups" });

    await userEvent.click(await screen.findByRole("button", { name: "Step down from Birch Lane" }));

    expect(api).toHaveBeenCalledWith("/api/groups/5/subcaptains/1", "DELETE");
    expect(screen.queryByRole("heading", { name: "Birch Lane" })).not.toBeInTheDocument();
  });

  it("keeps the group if the sub-captain cancels", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const api = mockApi({ ...loggedIn, "/api/groups": { groups: [helping] } });
    renderPage(<Groups />, { path: "/groups" });

    await userEvent.click(await screen.findByRole("button", { name: "Step down from Birch Lane" }));

    expect(api).not.toHaveBeenCalledWith("/api/groups/5/subcaptains/1", "DELETE");
    expect(screen.getByRole("heading", { name: "Birch Lane" })).toBeInTheDocument();
  });

  it("says so if stepping down fails", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    mockApi({ ...loggedIn, "/api/groups": { groups: [helping] }, "DELETE /api/groups/5/subcaptains/1": new TypeError("offline") });
    renderPage(<Groups />, { path: "/groups" });

    await userEvent.click(await screen.findByRole("button", { name: "Step down from Birch Lane" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't step down");
  });
});
