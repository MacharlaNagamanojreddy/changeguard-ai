"use client";

// Three.js is large and needs a browser, so scenes load after the page.
import dynamic from "next/dynamic";

export const Backdrop = dynamic(() => import("./Backdrop"), { ssr: false });
export const HeroScene = dynamic(() => import("./HeroScene"), { ssr: false });
export const ImpactScene = dynamic(() => import("./ImpactScene"), {
  ssr: false,
  loading: () => <p className="text-sm text-muted">Loading the 3D view…</p>,
});
