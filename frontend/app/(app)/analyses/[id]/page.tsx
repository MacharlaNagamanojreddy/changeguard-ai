"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { useWorkspace } from "@/components/AppShell";
import { ImpactGraph } from "@/components/ImpactGraph";
import { RiskGauge } from "@/components/RiskGauge";
import { ImpactScene } from "@/components/three/Lazy";
import {
  Bar, Button, Card, CATEGORY_COLOR, Empty, ErrorNote, Loading, Pill, Readiness,
} from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useLoad, usePolling } from "@/lib/hooks";
import type { AnalysisDetail, AnalysisSummary } from "@/lib/types";

function Citations({ ids }: { ids: string[] }) {
  return (
    <span className="ml-1 inline-flex flex-wrap gap-1 align-middle">
      {ids.slice(0, 8).map((id) => (
        <a key={id} href={`#evidence-${id}`} className="rounded border border-line px-1 font-mono text-[10px] text-muted">
          {id}
        </a>
      ))}
    </span>
  );
}

export default function AnalysisPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { can } = useWorkspace();
  const { data, error, reload } = useLoad<AnalysisDetail>(`/analyses/${id}`);
  const action = useAction();
  const [preview, setPreview] = useState<{ id: string; markdown: string }>();
  const [view, setView] = useState<"3d" | "2d">("3d");
  const flat = useCallback(() => setView("2d"), []);
  usePolling(data?.status === "queued" || data?.status === "running", reload);

  if (error) return <ErrorNote message={error} />;
  if (!data) return <Loading />;

  const { report, explanation, pull_request: pull, repository } = data;
  const header = (
    <div>
      <Link href={`/repositories/${repository.id}`} className="text-sm text-muted underline-offset-4 hover:underline">
        {repository.full_name} #{pull.number}
      </Link>
      <h1 className="gradient-text enter text-3xl font-semibold tracking-tight sm:text-4xl">{pull.title}</h1>
    </div>
  );
  if (!report || !explanation) {
    return (
      <>
        {header}
        {data.status === "failed" ? <ErrorNote message={data.error ?? "Failed."} /> : <p>Analyzing the change…</p>}
      </>
    );
  }

  const { score, tests, impact } = report;
  const reanalyze = () =>
    action.run(async () => {
      const next = await api<AnalysisSummary>(`/pull-requests/${pull.id}/analyze`, { method: "POST" });
      router.push(`/analyses/${next.id}`);
    });

  return (
    <>
      {header}
      <div className="flex flex-wrap items-center gap-3 text-sm text-muted">
        <Readiness status={report.readiness.status} />
        <span>Commit <code className="font-mono">{report.head_sha.slice(0, 10)}</code></span>
        <span>
          {report.summary.files} file(s), +{report.summary.additions} −{report.summary.deletions}
        </span>
        {!repository.is_demo && can("member") && (
          <Button secondary disabled={action.busy} onClick={reanalyze}>Re-analyze</Button>
        )}
      </div>
      <ErrorNote message={action.error} />
      {report.readiness.blockers.length > 0 && (
        <ErrorNote message={`Blocking: ${report.readiness.blockers.join("; ")}`} />
      )}

      <div className="grid gap-5 md:grid-cols-[1fr_2fr]">
        <Card title="Risk score">
          {score.estimate === null ? (
            <p>Not enough evidence to score.</p>
          ) : (
            <>
              <RiskGauge
                estimate={score.estimate}
                lower={score.determined ? score.estimate : score.lower}
                upper={score.determined ? score.estimate : score.upper}
                category={score.category!}
              />
              <p className="mt-1 text-center">
                <Pill color={CATEGORY_COLOR[score.category!]}>
                  {score.category} {!score.determined && "(provisional)"}
                </Pill>
              </p>
              {!score.determined && (
                <p className="mt-3 text-sm text-muted">
                  With the missing evidence the score could be anywhere from {Math.round(score.lower)} to{" "}
                  {Math.round(score.upper)}.
                </p>
              )}
            </>
          )}
          <p className="mt-3 text-sm text-muted">
            Evidence coverage {Math.round(score.evidence_coverage * 100)}%
          </p>
        </Card>
        <Card title="Factors">
          <ul className="flex flex-col gap-3">
            {report.factors.map((factor) => (
              <li key={factor.key}>
                <div className="flex justify-between text-sm">
                  <span>{factor.name} <span className="text-muted">({Math.round(factor.weight * 100)}%)</span></span>
                  <span className="tabular-nums">{factor.value === null ? "no data" : Math.round(factor.value)}</span>
                </div>
                {factor.value !== null && (
                  <Bar value={factor.value} max={100} label={`${factor.name}: ${factor.value} of 100`} />
                )}
                <p className="mt-1 text-xs text-muted">{factor.reason}<Citations ids={factor.evidence} /></p>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card
        title="Explanation"
        aside={
          data.model_configured && can("member") && (
            <Button
              secondary
              disabled={action.busy}
              onClick={() =>
                action.run(async () => {
                  await api(`/analyses/${id}/explain`, { method: "POST" });
                  reload();
                })
              }
            >
              Ask the local model
            </Button>
          )
        }
      >
        <p>{explanation.summary}</p>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">
          {explanation.points.map((point, index) => (
            <li key={index}>{point.text}<Citations ids={point.evidence} /></li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-muted">
          Written by {explanation.provider === "template" ? "a fixed template (no language model)" : explanation.provider}.
          {explanation.note && ` ${explanation.note}`}
        </p>
      </Card>

      <Card title="Recommended checks">
        {report.recommendations.length === 0 && <Empty>Nothing specific to recommend.</Empty>}
        <ul className="flex flex-col gap-2 text-sm">
          {report.recommendations.map((item, index) => (
            <li key={index} className="flex gap-3">
              <span className="w-16 shrink-0 font-medium capitalize">{item.priority}</span>
              <span className="min-w-0 break-words">{item.text}<Citations ids={item.evidence} /></span>
            </li>
          ))}
        </ul>
      </Card>

      <Card title="What changed">
        <ul className="divide-y divide-line text-sm">
          {report.changed_files.map((file) => (
            <li key={file.path} className="py-2">
              <div className="flex flex-wrap justify-between gap-2">
                <span className="break-all font-mono">{file.path}</span>
                <span className="text-muted">
                  {file.status}, {file.types.join(", ")}, +{file.additions} −{file.deletions}
                </span>
              </div>
              {file.symbols.map((symbol) => (
                <div key={symbol.name} className="pl-4 text-muted">
                  {symbol.kind} <code className="font-mono text-foreground">{symbol.name}</code> {symbol.change}
                  {symbol.signature_changed && ", signature changed"}, complexity {symbol.complexity}
                </div>
              ))}
            </li>
          ))}
        </ul>
      </Card>

      <Card
        title="Impact"
        aside={
          <div className="flex gap-1" role="group" aria-label="Graph view">
            {(["3d", "2d"] as const).map((option) => (
              <Button key={option} secondary={view !== option} aria-pressed={view === option} onClick={() => setView(option)}>
                {option.toUpperCase()}
              </Button>
            ))}
          </div>
        }
      >
        <p className="mb-3 text-sm text-muted">
          {impact.dependents} non-test file(s) depend on the change, out of {impact.modules_total} parsed.
          Dashed boxes are tests. Based on imports only: dynamic calls and services are not visible.
        </p>
        {view === "3d" ? (
          <ImpactScene key={data.id} impact={impact} onUnsupported={flat} />
        ) : (
          <ImpactGraph impact={impact} />
        )}
      </Card>

      <Card title="Tests">
        <div className="grid gap-4 text-sm md:grid-cols-2">
          <div>
            <h3 className="font-medium">Coverage of changed lines</h3>
            {tests.coverage.percent === null ? (
              <Empty>No coverage data for the changed lines.</Empty>
            ) : (
              <p>{tests.coverage.percent}% ({tests.coverage.covered} of {tests.coverage.total})</p>
            )}
            {Object.entries(tests.coverage.uncovered).map(([path, lines]) => (
              <p key={path} className="text-muted">{path}: lines {lines.join(", ")} not covered</p>
            ))}
            <h3 className="mt-3 font-medium">CI results</h3>
            {tests.junit ? (
              <p>
                {tests.junit.total} run, {tests.junit.failed} failed, {tests.junit.skipped} skipped
              </p>
            ) : (
              <Empty>No test results uploaded for this commit.</Empty>
            )}
          </div>
          <div>
            <h3 className="font-medium">Tests linked to this change</h3>
            {tests.related.length === 0 && <Empty>None found.</Empty>}
            <ul className="max-h-48 overflow-y-auto font-mono text-xs">
              {tests.related.map((test) => <li key={test.path}>{test.path}</li>)}
            </ul>
          </div>
        </div>
      </Card>

      {(report.missing_evidence.length > 0 || report.limitations.length > 0) && (
        <Card title="Missing evidence and limitations">
          <ul className="list-disc pl-5 text-sm">
            {[...report.missing_evidence, ...report.limitations].map((item) => <li key={item}>{item}</li>)}
          </ul>
        </Card>
      )}

      <Card title="Evidence">
        <ul className="max-h-80 overflow-y-auto text-sm">
          {report.evidence.map((item) => (
            <li key={item.id} id={`evidence-${item.id}`} className="scroll-mt-4 py-0.5 target:bg-series/15">
              <code className="mr-2 font-mono text-xs text-muted">{item.id}</code>
              {item.summary}
              {item.file && <span className="text-muted"> ({item.file})</span>}
            </li>
          ))}
        </ul>
      </Card>

      {can("member") && (
        <Card title="After release">
          <p className="mb-3 text-sm text-muted">
            Record what happened. These labels are the data a future prediction model needs.
          </p>
          <div className="flex flex-wrap gap-2">
            {([["regression", "Caused a regression"], ["no_regression", "No problems"], [null, "Unknown"]] as const).map(
              ([value, label]) => (
                <Button
                  key={label}
                  secondary={data.outcome !== value}
                  aria-pressed={data.outcome === value}
                  disabled={action.busy}
                  onClick={() =>
                    action.run(async () => {
                      await api(`/analyses/${id}/outcome`, { json: { outcome: value } });
                      reload();
                    })
                  }
                >
                  {label}
                </Button>
              ),
            )}
          </div>
        </Card>
      )}

      <Card
        title="GitHub comment"
        aside={
          <Button
            secondary
            onClick={() =>
              action.run(async () => {
                const result = await api<{ markdown: string }>(`/analyses/${id}/comment`);
                setPreview({ id, markdown: result.markdown });
              })
            }
          >
            Preview
          </Button>
        }
      >
        {preview?.id === id ? (
          <>
            <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-lg border border-line p-3 text-xs">
              {preview.markdown}
            </pre>
            {!repository.is_demo && can("admin") && (
              <Button
                className="mt-3"
                disabled={action.busy}
                onClick={() => {
                  if (!window.confirm(`Publish this comment on ${repository.full_name} #${pull.number}?`)) return;
                  action.run(() => api(`/analyses/${id}/comment`, { json: { confirm: true } }));
                }}
              >
                Post to pull request
              </Button>
            )}
          </>
        ) : (
          <Empty>Nothing is posted until you confirm it.</Empty>
        )}
      </Card>
    </>
  );
}
