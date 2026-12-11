import Link from "next/link";

import { Logo } from "@/components/Logo";
import { HeroScene } from "@/components/three/Lazy";
import { Tilt } from "@/components/Tilt";

const STEPS = [
  ["01", "Read the change", "Changed functions and classes in Python, JavaScript and TypeScript."],
  ["02", "Trace the impact", "Every module that imports the changed code, three levels deep."],
  ["03", "Check the evidence", "Coverage of the changed lines, test failures, past fixes and incidents."],
  ["04", "Decide", "A reproducible score with a reason for every point. Missing evidence is shown as missing."],
];

const LEGEND = [
  ["#ff7a59", "The change"],
  ["#8b6cff", "Imports it"],
  ["#4f8cff", "Two steps away"],
  ["#22d3ee", "Three steps away"],
];

export default function Home() {
  return (
    <main>
      <section className="relative flex min-h-svh flex-col overflow-hidden">
        <HeroScene />
        <nav className="relative z-10 mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-5 text-sm">
          <Logo />
          <Link href="/login" className="rounded-full border border-line bg-black/30 px-4 py-1.5 hover:bg-white/10">
            Sign in
          </Link>
        </nav>
        <div className="relative z-10 mx-auto flex w-full max-w-6xl flex-1 flex-col justify-center px-6 pb-16">
          <div className="enter max-w-xl">
            <p className="mb-4 text-sm font-medium uppercase tracking-[0.25em] text-cyan-glow">
              Release risk, with evidence
            </p>
            <h1 className="gradient-text text-5xl font-semibold leading-[1.05] tracking-tight sm:text-7xl">
              See what your change touches.
            </h1>
            <p className="mt-6 text-lg text-muted">
              ChangeGuard AI follows a pull request through your code and shows what it affects,
              what is untested and how risky it is, before you release.
            </p>
            <div className="mt-9 flex flex-wrap gap-3 font-medium">
              <Link
                href="/register"
                className="rounded-xl bg-gradient-to-r from-[#7c5cff] to-[#2f7df4] px-6 py-3 shadow-[0_14px_40px_-12px_#7c5cff] transition hover:-translate-y-0.5"
              >
                Create an account
              </Link>
              <Link href="/login" className="rounded-xl border border-line bg-black/30 px-6 py-3 transition hover:-translate-y-0.5 hover:bg-white/10">
                Open the dashboard
              </Link>
            </div>
            <ul className="mt-10 flex flex-wrap gap-x-5 gap-y-2 text-xs text-muted">
              {LEGEND.map(([color, label]) => (
                <li key={label} className="flex items-center gap-2">
                  <span aria-hidden className="size-2.5 rounded-full" style={{ background: color, boxShadow: `0 0 10px ${color}` }} />
                  {label}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      <section className="mx-auto w-full max-w-6xl px-6 py-24">
        <h2 className="gradient-text text-3xl font-semibold">From diff to decision</h2>
        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map(([number, title, text]) => (
            <Tilt key={number} className="p-6">
              <div className="gradient-text font-mono text-4xl font-semibold">{number}</div>
              <h3 className="mt-5 font-medium">{title}</h3>
              <p className="mt-2 text-sm text-muted">{text}</p>
            </Tilt>
          ))}
        </div>
        <p className="mt-12 max-w-2xl text-sm text-muted">
          The score summarizes measurable signals. It does not predict that a change will or will
          not fail.
        </p>
      </section>
    </main>
  );
}
