// The captain's household list, and editing or removing a household.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ApiError, Household } from "../api";
import { loggedIn, mockApi, renderPage } from "../test/render";
import HouseholdForm from "./HouseholdForm";
import Households from "./Households";

const home: Household = {
  id: 9, groupId: 3, address: "123 Maple St, Kelowna", lat: 49.8, lng: -119.4,
  needsMobility: true, needsNoVehicle: false, hasPets: true, needsMedicalEquipment: false, hasPriorityNeeds: true,
  notes: "Use the side door", phone: "+12505550100", backupPhone: "+12505550101", optedOut: false, createdAt: "",
};
const lost: Household = { ...home, id: 10, address: "1 Nowhere Rd", lat: null, lng: null, notes: null, backupPhone: null, optedOut: true };

describe("Households page", () => {
  it("lists households with phones to call, needs and notes", async () => {
    mockApi({ ...loggedIn, "/api/groups/3/households": { group: { id: 3, name: "Maple Street" }, households: [home, lost] } });
    renderPage(<Households />, { path: "/groups/3/households", route: "/groups/:groupId/households" });

    const card = (await screen.findByRole("heading", { name: "123 Maple St, Kelowna" })).closest("li") as HTMLElement;
    expect(within(card).getByRole("link", { name: "+12505550100" })).toHaveAttribute("href", "tel:+12505550100");
    expect(card).toHaveTextContent("backup +12505550101");
    expect(card).toHaveTextContent("Mobility");
    expect(card).toHaveTextContent("Pets");
    expect(card).toHaveTextContent("Use the side door");
    expect(screen.getByText(/2 households have joined/)).toHaveTextContent("1 couldn't be placed on the map");
    const other = screen.getByRole("heading", { name: "1 Nowhere Rd" }).closest("li") as HTMLElement;
    expect(other).toHaveTextContent("Not on map");
    expect(other).toHaveTextContent("Opted out of texts");
  });

  it("lets a sub-captain see and call households, but not edit them", async () => {
    mockApi({ ...loggedIn, "/api/groups/3/households": { group: { id: 3, name: "Maple Street", role: "subcaptain" }, households: [home] } });
    renderPage(<Households />, { path: "/groups/3/households", route: "/groups/:groupId/households" });

    const card = (await screen.findByRole("heading", { name: "123 Maple St, Kelowna" })).closest("li") as HTMLElement;
    expect(within(card).getByRole("link", { name: "+12505550100" })).toBeInTheDocument();
    expect(within(card).queryByRole("link", { name: /Edit/ })).not.toBeInTheDocument();
    expect(screen.getByText(/You're a sub-captain/)).toBeInTheDocument();
  });

  it("explains what to do when no one has joined", async () => {
    mockApi({ ...loggedIn, "/api/groups/3/households": { group: { id: 3, name: "Maple Street" }, households: [] } });
    renderPage(<Households />, { path: "/groups/3/households", route: "/groups/:groupId/households" });

    expect(await screen.findByRole("heading", { name: "No one has joined yet" })).toBeInTheDocument();
  });

  it("explains when the group isn't the captain's", async () => {
    mockApi({ ...loggedIn, "/api/groups/3/households": new ApiError(404, {}) });
    renderPage(<Households />, { path: "/groups/3/households", route: "/groups/:groupId/households" });

    expect(await screen.findByRole("alert")).toHaveTextContent("That group doesn't exist, or it isn't one of yours.");
  });

  it("says so when the list can't be loaded", async () => {
    mockApi({ ...loggedIn, "/api/groups/3/households": new TypeError("Failed to fetch") });
    renderPage(<Households />, { path: "/groups/3/households", route: "/groups/:groupId/households" });

    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load households");
  });
});

describe("Edit a household", () => {
  const editPage = () => renderPage(<HouseholdForm />, { path: "/households/9/edit", route: "/households/:id/edit" });

  it("loads the household, saves changes and goes back to its group", async () => {
    const api = mockApi({ ...loggedIn, "/api/households/9": { household: home }, "PUT /api/households/9": { household: home } });
    editPage();
    const user = userEvent.setup();

    expect(await screen.findByDisplayValue("123 Maple St, Kelowna")).toBeInTheDocument();
    expect(screen.getByText(/\+12505550100 · backup \+12505550101/)).toBeInTheDocument(); // phones shown, not editable
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(await screen.findByTestId("location")).toHaveTextContent("/groups/3/households");
    expect(api).toHaveBeenCalledWith("/api/households/9", "PUT", expect.objectContaining({
      address: "123 Maple St, Kelowna", notes: "Use the side door", needsMobility: true, hasPets: true,
    }));
  });

  it("warns when the address isn't on the map", async () => {
    mockApi({ ...loggedIn, "/api/households/10": { household: lost }, "PUT /api/households/10": { household: lost } });
    renderPage(<HouseholdForm />, { path: "/households/10/edit", route: "/households/:id/edit" });

    expect(await screen.findByText(/isn't on the map yet/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByTestId("location")).toHaveTextContent("/groups/3/households");
  });

  it("shows an address problem under the field", async () => {
    mockApi({
      ...loggedIn, "/api/households/9": { household: home },
      "PUT /api/households/9": new ApiError(400, { errors: { address: ["Enter your street address."] } }),
    });
    editPage();

    await userEvent.click(await screen.findByRole("button", { name: "Save changes" }));
    expect(await screen.findByText("Enter your street address.")).toBeInTheDocument();
  });

  it("removes the household only after confirming", async () => {
    const api = mockApi({ ...loggedIn, "/api/households/9": { household: home }, "DELETE /api/households/9": undefined });
    editPage();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Remove household" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(api).not.toHaveBeenCalledWith("/api/households/9", "DELETE");

    await user.click(screen.getByRole("button", { name: "Remove household" }));
    await user.click(screen.getByRole("button", { name: "Yes, remove it" }));
    expect(await screen.findByTestId("location")).toHaveTextContent("/groups/3/households");
    expect(api).toHaveBeenCalledWith("/api/households/9", "DELETE");
  });

  it("shows the server's reason when removing fails", async () => {
    mockApi({
      ...loggedIn, "/api/households/9": { household: home },
      "DELETE /api/households/9": new ApiError(409, { error: "End the check-in with All clear before removing a household." }),
    });
    editPage();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Remove household" }));
    await user.click(screen.getByRole("button", { name: "Yes, remove it" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("End the check-in with All clear");
  });

  it("explains when the household isn't in the captain's groups", async () => {
    mockApi({ ...loggedIn, "/api/households/9": new ApiError(404, {}) });
    editPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("isn't in one of your groups");
  });
});
