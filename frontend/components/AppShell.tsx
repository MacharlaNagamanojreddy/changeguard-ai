"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, type ReactNode, useContext, useEffect, useState } from "react";

import { api, ApiError } from "@/lib/api";
import type { Me, Organization, Role } from "@/lib/types";

import { Logo } from "./Logo";
import { ErrorNote, Loading } from "./ui";

const Workspace = createContext<{ me: Me; organization: Organization } | null>(null);
const ORDER: Role[] = ["viewer", "member", "admin", "owner"];

export function useWorkspace() {
  const workspace = useContext(Workspace)!;
  return {
    ...workspace,
    can: (role: Role) => ORDER.indexOf(workspace.organization.role) >= ORDER.indexOf(role),
  };
}

const LINKS = [
  ["/dashboard", "Overview"],
  ["/repositories", "Repositories"],
  ["/analytics", "Analytics"],
  ["/settings", "Settings"],
];

export function AppShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me>();
  const [error, setError] = useState<string>();
  const [organizationId, setOrganizationId] = useState<number>();

  useEffect(() => {
    api<Me>("/auth/me")
      .then(setMe)
      .catch((caught: ApiError) => {
        if (caught.status === 401) router.replace("/login");
        else setError(caught.message);
      });
  }, [router]);

  if (error) return <div className="p-8"><ErrorNote message={error} /></div>;
  if (!me) return <div className="p-8"><Loading /></div>;
  const organization =
    me.organizations.find((o) => o.id === organizationId) ?? me.organizations[0];
  if (!organization) {
    return <div className="p-8">Your account does not belong to an organization.</div>;
  }

  const signOut = async () => {
    await api("/auth/logout", { method: "POST" });
    // A full load, so no data from this account stays in memory.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/login");
  };

  return (
    <Workspace.Provider value={{ me, organization }}>
      <header className="sticky top-0 z-20 border-b border-line bg-[#080a16]/75 backdrop-blur-xl">
        <nav className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-2 gap-y-2 px-6 py-3 text-sm">
          <Link href="/dashboard" className="mr-4">
            <Logo />
          </Link>
          {LINKS.map(([href, label]) => (
            <Link
              key={href}
              href={href}
              aria-current={pathname.startsWith(href) ? "page" : undefined}
              className={`rounded-full px-3.5 py-1.5 transition ${
                pathname.startsWith(href)
                  ? "bg-white/10 font-medium shadow-[inset_0_0_0_1px_rgba(160,170,255,0.3)]"
                  : "text-muted hover:text-foreground"
              }`}
            >
              {label}
            </Link>
          ))}
          <div className="ml-auto flex items-center gap-3">
            {me.organizations.length > 1 && (
              <select
                aria-label="Organization"
                className="rounded-lg border border-line bg-surface px-2 py-1"
                value={organization.id}
                onChange={(event) => setOrganizationId(Number(event.target.value))}
              >
                {me.organizations.map((o) => (
                  <option key={o.id} value={o.id}>{o.name}</option>
                ))}
              </select>
            )}
            <span className="text-muted">{me.email}</span>
            <button onClick={signOut} className="rounded-full border border-line px-3 py-1 hover:bg-white/10">
              Sign out
            </button>
          </div>
        </nav>
      </header>
      <main className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-6 py-10">{children}</main>
    </Workspace.Provider>
  );
}
