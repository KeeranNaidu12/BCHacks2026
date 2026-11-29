import { useId } from "react";

const HOMES = [59, 161, 263];
const TREES = [
  [15, 70], [40, 84], [65, 98], [300, 70], [325, 84], [345, 98],
];

/** Okanagan landscape: a phone connecting three homes. */
export default function Landscape() {
  const titleId = useId();
  return (
    <svg className="landscape" viewBox="0 0 360 210" role="img" aria-labelledby={titleId}>
      <title id={titleId}>A phone connects three homes among Okanagan mountains and pine trees.</title>
      <rect width="360" height="210" fill="var(--sage-light)" />
      <circle cx="290" cy="62" r="34" fill="var(--ember)" />
      <path d="M0 110 L85 36 L175 120 L240 55 L360 127 V210 H0Z" fill="var(--sage)" />
      <path d="M0 135 L100 89 L199 150 L290 103 L360 146 V210 H0Z" fill="var(--hill)" />
      {TREES.map(([x, y]) => (
        <path key={`${x}-${y}`} d={`M${x} ${y} l-18 72 h36Z`} fill="var(--forest)" />
      ))}
      <path d="M0 166 Q120 135 230 165 T360 158 V210 H0Z" fill="var(--forest)" />
      <g stroke="var(--paper)" strokeWidth="1.6" fill="none" strokeDasharray="4 3">
        <path d="M180 68 V111 H78 V156 M180 111 V156 M180 111 H282 V156" />
      </g>
      <rect x="155" y="18" width="50" height="65" rx="6" fill="var(--paper)" stroke="var(--forest)" strokeWidth="2" />
      <rect x="161" y="26" width="38" height="40" rx="2" fill="var(--forest)" />
      <path d="M169 43 H191 M169 50 H186" stroke="var(--white)" strokeWidth="2" strokeLinecap="round" />
      <circle cx="180" cy="75" r="3" fill="var(--forest)" />
      {HOMES.map((x) => (
        <g key={x} transform={`translate(${x} 145)`}>
          <path d="M0 16 L19 0 L38 16 H33 V41 H5 V16Z" fill="var(--paper)" />
          <path
            d="M11 23 L17 29 L27 18"
            stroke="var(--forest)"
            strokeWidth="4"
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
        </g>
      ))}
    </svg>
  );
}
