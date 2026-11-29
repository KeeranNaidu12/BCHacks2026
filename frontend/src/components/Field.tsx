import { InputHTMLAttributes } from "react";

type FieldProps = {
  id: string;
  label: string;
  errors?: string[];
  help?: string;
} & InputHTMLAttributes<HTMLInputElement>;

/** A labelled input with its validation errors and optional help text. */
export default function Field({ id, label, errors = [], help, ...input }: FieldProps) {
  const helpId = help ? `${id}-help` : undefined;
  return (
    <>
      <label htmlFor={id}>{label}</label>
      <input id={id} name={id} aria-describedby={helpId} aria-invalid={errors.length > 0 || undefined} {...input} />
      {errors.map((error) => (
        <p key={error} className="field-error">
          {error}
        </p>
      ))}
      {help && (
        <p id={helpId} className="field-help">
          {help}
        </p>
      )}
    </>
  );
}
