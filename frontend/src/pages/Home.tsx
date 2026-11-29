import { Link } from "react-router-dom";

import Landscape from "../components/Landscape";
import { useTitle } from "../useTitle";

const ICON = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.6,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const;

const STEPS = [
  {
    title: "Connect",
    text: "Join your local phone tree.",
    icon: (
      <>
        <circle cx="9" cy="7" r="3" />
        <path d="M3 21v-3a6 6 0 0 1 12 0v3M17 4a3 3 0 0 1 0 6m1 4a5 5 0 0 1 3 5v2" />
      </>
    ),
  },
  {
    title: "Check in",
    text: "Reply by text during an evacuation.",
    icon: <path d="M21 11a9 9 0 0 1-9 9 10 10 0 0 1-4-.8L3 21l1.8-5A9 9 0 1 1 21 11Z" />,
  },
  {
    title: "Coordinate",
    text: "See who still needs help.",
    icon: <path d="m3 11 9-8 9 8M5 10v11h5v-7h4v7h5V10" />,
  },
];

export default function Home() {
  useTitle("Take care of your neighbours");
  return (
    <main>
      <section className="hero">
        <div className="hero-copy">
          <p className="eyebrow">The neighbourhood phone tree, reimagined.</p>
          <h1>Take care of your neighbours.</h1>
          <p className="intro">
            A simple text message can help your community know who is safe and who still needs help during a
            wildfire evacuation.
          </p>
          <div className="actions">
            <Link className="button primary" to="/signup">
              Create a neighbourhood
            </Link>
            <Link className="button outline" to="/preview/join">
              Join a group
            </Link>
          </div>
        </div>
        <div className="hero-art">
          <Landscape />
        </div>
      </section>
      <section id="how-it-works" className="how wrap">
        <p className="eyebrow">Community first</p>
        <h2>Three steps. One connected neighbourhood.</h2>
        <div className="steps">
          {STEPS.map((step, index) => (
            <article className="step" key={step.title}>
              <span className="step-number">{String(index + 1).padStart(2, "0")}</span>
              <svg className="step-icon" aria-hidden="true" {...ICON}>
                {step.icon}
              </svg>
              <h3>{step.title}</h3>
              <p>{step.text}</p>
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}
