import { NEEDS, Needs } from "../needs";

type Props = {
  legend: string;
  value: Needs;
  onChange: (value: Needs) => void;
  disabled?: boolean;
};

/** The four household needs as checkboxes. */
export default function NeedsFieldset({ legend, value, onChange, disabled }: Props) {
  return (
    <fieldset className="needs" disabled={disabled}>
      <legend>{legend}</legend>
      {NEEDS.map(({ key, label }) => (
        <label className="check" key={key}>
          <input type="checkbox" checked={value[key]} onChange={(e) => onChange({ ...value, [key]: e.target.checked })} />
          {label}
        </label>
      ))}
    </fieldset>
  );
}
