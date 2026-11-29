import { Household } from "./api";

export type NeedKey = "needsMobility" | "needsNoVehicle" | "hasPets" | "needsMedicalEquipment";
export type Needs = Record<NeedKey, boolean>;

/** The four needs a household can tick, in the order the forms show them. */
export const NEEDS: { key: NeedKey; label: string; short: string }[] = [
  { key: "needsMobility", label: "Someone needs help moving (mobility)", short: "Mobility" },
  { key: "needsNoVehicle", label: "No vehicle to leave in", short: "No vehicle" },
  { key: "needsMedicalEquipment", label: "Medical equipment that needs power or transport", short: "Medical equipment" },
  { key: "hasPets", label: "Pets", short: "Pets" },
];

export const NO_NEEDS: Needs = { needsMobility: false, needsNoVehicle: false, hasPets: false, needsMedicalEquipment: false };

export function needsOf(household: Household): Needs {
  return Object.fromEntries(NEEDS.map(({ key }) => [key, household[key]])) as Needs;
}
