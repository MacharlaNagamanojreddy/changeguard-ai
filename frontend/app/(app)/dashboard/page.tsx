"use client";

import Link from "next/link";

import { useWorkspace } from "@/components/AppShell";
import { Card, Empty, ErrorNote, Loading, Readiness, RiskPill, StatTile } from "@/components/ui";
import { useLoad } from "@/lib/hooks";
import type { Overview } from "@/lib/types";

export default function DashboardPage() {
  const { organization } = useWorkspace();
  const { data, error } = useLoad<Overview>(
    `/analytics/overview?organization_id=${organization.id}`,
  );
  if (error) return <ErrorNote message={error} />;
  if (!data) return <Loading />;

  return (
    <>
      <h1 className="gradient-text enter text-4xl font-semibold tracking-tight">Engineering overview</h1>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <StatTile label="Analyzed PRs" value={data.analyzed_pull_requests} />
        <StatTile label="High or critical" value={data.high_risk} />
        <StatTile label="Open warnings" value={data.open_warnings} />
        <StatTile label="Repositories" value={data.repositories} />
      </div>
      <Card title="Recent pull requests">
        {data.recent.length === 0 ? (
          <Empty>
            Nothing analyzed yet. <Link href="/repositories" className="underline">Connect a repository</Link>.
          </Empty>
        ) : (
          <ul className="flex flex-col gap-2.5">
            {data.recent.map((item) => (
              <li key={item.id}>
                <Link href={`/analyses/${item.id}`} className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-black/25 px-4 py-3 transition hover:-translate-y-0.5 hover:border-violet-glow hover:shadow-[0_16px_30px_-18px_#7c5cff]">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{item.title}</span>
                    <span className="text-xs text-muted">{item.repository} #{item.number}</span>
                  </span>
                  <RiskPill analysis={item} />
                  {item.readiness && <Readiness status={item.readiness} />}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}
