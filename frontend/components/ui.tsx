import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";

import type { AnalysisSummary } from "@/lib/types";

import { Tilt } from "./Tilt";

export function Card({ title, children, aside }: { title?: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className="glass enter rounded-2xl p-5 sm:p-6">
      {(title || aside) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="font-medium">{title}</h2>
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

export function Button({
  secondary,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { secondary?: boolean }) {
  const style = secondary
    ? "border border-line bg-white/5 hover:bg-white/10"
    : "bg-gradient-to-r from-[#7c5cff] to-[#2f7df4] text-white shadow-[0_8px_24px_-8px_#7c5cff] hover:brightness-110";
  return (
    <button
      className={`rounded-xl px-4 py-2 text-sm font-medium transition hover:-translate-y-px active:translate-y-0 disabled:translate-y-0 disabled:opacity-50 ${style} ${className}`}
      {...props}
    />
  );
}

export function Field({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span className="text-muted">{label}</span>
      <input
        className="rounded-xl border border-line bg-black/30 px-3 py-2 outline-none transition focus:border-violet-glow focus:shadow-[0_0_0_3px_rgba(139,108,255,0.25)]"
        {...props}
      />
    </label>
  );
}

export function ErrorNote({ message }: { message?: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-lg border border-critical/40 bg-critical/10 px-3 py-2 text-sm">
      {message}
    </p>
  );
}

export const Loading = () => <p className="text-sm text-muted">Loading…</p>;
export const Empty = ({ children }: { children: ReactNode }) => (
  <p className="text-sm text-muted">{children}</p>
);

// Severity colours always travel with a text label, never colour alone.
export const CATEGORY_COLOR: Record<string, string> = {
  Low: "bg-good",
  Moderate: "bg-warning",
  High: "bg-serious",
  Critical: "bg-critical",
  Unscored: "bg-foreground/30",
};

export const READINESS: Record<string, { label: string; color: string; icon: string }> = {
  ready: { label: "Ready", color: "bg-good", icon: "✓" },
  needs_review: { label: "Needs review", color: "bg-warning", icon: "!" },
  not_ready: { label: "Not ready", color: "bg-critical", icon: "✕" },
  insufficient_evidence: { label: "Insufficient evidence", color: "bg-foreground/30", icon: "?" },
};

export function Pill({ color, children }: { color: string; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-line bg-black/30 px-2.5 py-0.5 text-xs">
      <span aria-hidden className={`size-2 rounded-full shadow-[0_0_8px] shadow-current ${color}`} />
      {children}
    </span>
  );
}

export function Readiness({ status }: { status: string }) {
  const item = READINESS[status];
  return (
    <Pill color={item.color}>
      <span aria-hidden>{item.icon}</span> {item.label}
    </Pill>
  );
}

export function RiskPill({ analysis }: { analysis: AnalysisSummary | null }) {
  if (!analysis) return <span className="text-xs text-muted">Not analyzed</span>;
  if (analysis.status === "failed") return <Pill color="bg-critical">Analysis failed</Pill>;
  if (analysis.status !== "completed") return <Pill color="bg-foreground/30">Analyzing…</Pill>;
  if (analysis.score === null) return <Pill color="bg-foreground/30">Unscored</Pill>;
  return (
    <Pill color={CATEGORY_COLOR[analysis.category!]}>
      {Math.round(analysis.score)}/100 {analysis.category}
      {!analysis.determined && " (provisional)"}
    </Pill>
  );
}

export function StatTile({ label, value }: { label: string; value: ReactNode }) {
  return (
    <Tilt className="enter p-5">
      <div className="text-sm text-muted">{label}</div>
      <div className="gradient-text mt-1 text-4xl font-semibold">{value}</div>
    </Tilt>
  );
}

/** One horizontal bar with its value written beside it. */
export function Bar({ value, max, color = "bg-series", label }: { value: number; max: number; color?: string; label: string }) {
  return (
    <div className="h-2 w-full rounded-full bg-foreground/5" title={label}>
      <div
        className={`h-2 rounded-r-[4px] ${color}`}
        style={{ width: `${max ? (100 * value) / max : 0}%` }}
      />
    </div>
  );
}
