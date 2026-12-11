import { Suspense } from "react";

import { AppShell } from "@/components/AppShell";

export default function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<p className="p-8 text-sm text-muted">Loading…</p>}>
      <AppShell>{children}</AppShell>
    </Suspense>
  );
}
