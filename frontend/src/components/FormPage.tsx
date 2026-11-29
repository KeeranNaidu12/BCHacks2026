import { ReactNode } from "react";

import Landscape from "./Landscape";

/** Two-column form layout: the form on the left, the landscape illustration on the right. */
export default function FormPage({ children }: { children: ReactNode }) {
  return (
    <main className="form-page">
      <section className="form-panel">{children}</section>
      <div className="form-art">
        <Landscape />
      </div>
    </main>
  );
}
