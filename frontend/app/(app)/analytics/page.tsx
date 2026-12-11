"use client";

import { useWorkspace } from "@/components/AppShell";
import { Bar, Card, CATEGORY_COLOR, Empty, ErrorNote, Loading, READINESS } from "@/components/ui";
import { useLoad } from "@/lib/hooks";
import type { Overview } from "@/lib/types";

function Distribution({ rows }: { rows: { label: string; count: number; color: string }[] }) {
  const max = Math.max(...rows.map((row) => row.count), 1);
  return (
    <table className="w-full text-sm">
      <tbody>
        {rows.map((row) => (
          <tr key={row.label}>
            <th scope="row" className="w-48 py-1.5 text-left font-normal">{row.label}</th>
            <td><Bar value={row.count} max={max} color={row.color} label={`${row.label}: ${row.count}`} /></td>
            <td className="w-12 text-right tabular-nums">{row.count}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function AnalyticsPage() {
  const { organization } = useWorkspace();
  const { data, error } = useLoad<Overview>(
    `/analytics/overview?organization_id=${organization.id}`,
  );
  if (error) return <ErrorNote message={error} />;
  if (!data) return <Loading />;
  const { outcomes } = data;

  return (
    <>
      <h1 className="gradient-text enter text-4xl font-semibold tracking-tight">Analytics</h1>
      <p className="text-sm text-muted">Latest completed analysis of each pull request.</p>
      <Card title="Pull requests by risk category">
        <Distribution
          rows={Object.entries(data.categories).map(([label, count]) => ({
            label, count, color: CATEGORY_COLOR[label],
          }))}
        />
      </Card>
      <Card title="Pull requests by release readiness">
        <Distribution
          rows={Object.entries(READINESS).map(([key, item]) => ({
            label: item.label, count: data.readiness[key] ?? 0, color: item.color,
          }))}
        />
      </Card>
      <Card title="Recorded outcomes">
        {outcomes.recorded === 0 ? (
          <Empty>No outcomes recorded yet. Add them on an analysis page after release.</Empty>
        ) : (
          <p className="text-sm">
            {outcomes.recorded} recorded, {outcomes.regressions} regression(s), of which{" "}
            {outcomes.regressions_rated_high} had been rated High or Critical. Too few outcomes say
            nothing about accuracy.
          </p>
        )}
      </Card>
    </>
  );
}
