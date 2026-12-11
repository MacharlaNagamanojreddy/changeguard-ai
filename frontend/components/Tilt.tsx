"use client";

import type { PointerEvent, ReactNode } from "react";

/** A glass panel that leans toward the pointer. */
export function Tilt({ children, className = "" }: { children: ReactNode; className?: string }) {
  const move = (event: PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width;
    const y = (event.clientY - box.top) / box.height;
    const style = event.currentTarget.style;
    style.setProperty("--ry", `${(x - 0.5) * 9}deg`);
    style.setProperty("--rx", `${(0.5 - y) * 9}deg`);
    style.setProperty("--mx", `${x * 100}%`);
    style.setProperty("--my", `${y * 100}%`);
  };
  const reset = (event: PointerEvent<HTMLDivElement>) => {
    event.currentTarget.style.removeProperty("--rx");
    event.currentTarget.style.removeProperty("--ry");
  };
  return (
    <div onPointerMove={move} onPointerLeave={reset} className={`glass tilt rounded-2xl ${className}`}>
      {children}
    </div>
  );
}
