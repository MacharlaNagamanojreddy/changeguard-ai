const COLORS: Record<string, string> = {
  Low: "#0ca30c",
  Moderate: "#fab219",
  High: "#ec835a",
  Critical: "#d03b3b",
};
const RADIUS = 80;
const SWEEP = 270;
const LENGTH = 2 * Math.PI * RADIUS * (SWEEP / 360);

/** An arc from 0 to 100. A pale band shows the range left open by missing evidence. */
export function RiskGauge({
  estimate,
  lower,
  upper,
  category,
}: {
  estimate: number;
  lower: number;
  upper: number;
  category: string;
}) {
  const arc = (from: number, to: number) => ({
    cx: 100,
    cy: 100,
    r: RADIUS,
    fill: "none",
    transform: "rotate(135 100 100)",
    strokeDasharray: `${((to - from) / 100) * LENGTH} 999`,
    strokeDashoffset: -(from / 100) * LENGTH,
  });
  return (
    <svg viewBox="0 0 200 185" className="mx-auto w-full max-w-60" role="img" aria-label={`Risk score ${Math.round(estimate)} of 100, ${category}`}>
      <circle {...arc(0, 100)} stroke="rgba(255,255,255,0.08)" strokeWidth={14} strokeLinecap="round" />
      {upper > lower && <circle {...arc(lower, upper)} stroke="rgba(255,255,255,0.2)" strokeWidth={14} />}
      <circle
        {...arc(0, Math.max(estimate, 0.5))}
        stroke={COLORS[category]}
        strokeWidth={14}
        strokeLinecap="round"
        style={{ filter: `drop-shadow(0 0 7px ${COLORS[category]})` }}
      />
      <text x={100} y={108} textAnchor="middle" className="fill-foreground text-5xl font-semibold">
        {Math.round(estimate)}
      </text>
      <text x={100} y={132} textAnchor="middle" className="fill-muted text-sm">out of 100</text>
    </svg>
  );
}
