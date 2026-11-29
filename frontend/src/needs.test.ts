import { describe, expect, it } from "vitest";

import type { Household } from "./api";
import { NEEDS, NO_NEEDS, needsOf } from "./needs";

describe("needs", () => {
  it("lists the four needs the forms show, in order", () => {
    expect(NEEDS.map((need) => need.key)).toEqual(["needsMobility", "needsNoVehicle", "needsMedicalEquipment", "hasPets"]);
    expect(Object.values(NO_NEEDS).every((value) => value === false)).toBe(true);
  });

  it("picks only the needs out of a household", () => {
    const household = {
      id: 1, address: "123 Maple St", needsMobility: true, needsNoVehicle: false,
      hasPets: true, needsMedicalEquipment: false, phone: "+12505550100",
    } as Household;

    expect(needsOf(household)).toEqual({
      needsMobility: true, needsNoVehicle: false, hasPets: true, needsMedicalEquipment: false,
    });
  });
});
