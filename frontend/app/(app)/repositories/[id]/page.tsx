"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import type { FormEvent } from "react";

import { useWorkspace } from "@/components/AppShell";
import { Button, Card, Empty, ErrorNote, Field, Loading, Readiness, RiskPill } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useLoad, usePolling } from "@/lib/hooks";
import type { AnalysisSummary, Pull, Repository } from "@/lib/types";

type Incident = { id: number; title: string; occurred_on: string; files: string[] };

export default function RepositoryPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { can } = useWorkspace();
  const repository = useLoad<Repository>(`/repositories/${id}`);
  const pulls = useLoad<Pull[]>(`/repositories/${id}/pull-requests`);
  const incidents = useLoad<Incident[]>(`/repositories/${id}/incidents`);
  const action = useAction();
  const upload = useAction();
  const incident = useAction();
  const settings = useAction();

  const running = pulls.data?.some(
    (p) => p.analysis?.status === "queued" || p.analysis?.status === "running",
  );
  usePolling(Boolean(running), pulls.reload);

  if (repository.error) return <ErrorNote message={repository.error} />;
  if (!repository.data) return <Loading />;
  const repo = repository.data;

  const analyze = (number: number) =>
    action.run(async () => {
      const analysis = await api<AnalysisSummary>(`/repositories/${id}/pull-requests`, {
        json: { number },
      });
      router.push(`/analyses/${analysis.id}`);
    });

  const submit = async (
    event: FormEvent<HTMLFormElement>,
    runner: ReturnType<typeof useAction>,
    send: (data: FormData) => Promise<unknown>,
    after: () => void,
  ) => {
    event.preventDefault();
    const form = event.currentTarget;
    if (await runner.run(() => send(new FormData(form)))) {
      form.reset();
      after();
    }
  };

  return (
    <>
      <h1 className="gradient-text enter text-4xl font-semibold tracking-tight">{repo.full_name}</h1>
      {repo.is_demo && (
        <p className="text-sm text-muted">
          Demo data: the reports are real engine output on a sample repository. The incident and CI
          results are invented.
        </p>
      )}

      <Card
        title="Pull requests"
        aside={
          !repo.is_demo && can("member") && (
            <Button
              secondary
              disabled={action.busy}
              onClick={() =>
                action.run(async () => {
                  await api(`/repositories/${id}/pull-requests/sync`, { method: "POST" });
                  pulls.reload();
                })
              }
            >
              Fetch open PRs
            </Button>
          )
        }
      >
        {!repo.is_demo && can("member") && (
          <form
            className="mb-4 flex flex-wrap items-end gap-3"
            onSubmit={(event) => {
              event.preventDefault();
              analyze(Number(new FormData(event.currentTarget).get("number")));
            }}
          >
            <Field label="Pull request number" name="number" type="number" min={1} required />
            <Button disabled={action.busy}>Analyze</Button>
          </form>
        )}
        <ErrorNote message={action.error ?? pulls.error} />
        {pulls.data?.length === 0 && <Empty>No pull requests yet.</Empty>}
        <ul className="divide-y divide-line">
          {pulls.data?.map((pull) => (
            <li key={pull.id} className="flex flex-wrap items-center gap-3 py-3">
              <span className="min-w-0 flex-1">
                {pull.analysis ? (
                  <Link href={`/analyses/${pull.analysis.id}`} className="font-medium underline-offset-4 hover:underline">
                    {pull.title}
                  </Link>
                ) : (
                  <span className="font-medium">{pull.title}</span>
                )}
                <span className="block text-xs text-muted">#{pull.number} {pull.state}</span>
              </span>
              <RiskPill analysis={pull.analysis} />
              {pull.analysis?.readiness && <Readiness status={pull.analysis.readiness} />}
              {!repo.is_demo && can("member") && (
                <Button secondary disabled={action.busy} onClick={() => analyze(pull.number)}>
                  {pull.analysis ? "Re-analyze" : "Analyze"}
                </Button>
              )}
            </li>
          ))}
        </ul>
      </Card>

      {can("member") && (
        <Card title="Upload CI evidence">
          <p className="mb-3 text-sm text-muted">
            Coverage (Cobertura XML or LCOV) or test results (JUnit XML) for one commit. Then analyze
            that pull request again.
          </p>
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) =>
              submit(event, upload, (form) => api(`/repositories/${id}/evidence`, { form }), () => {})
            }
          >
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted">Kind</span>
              <select name="kind" className="rounded-lg border border-line bg-surface px-3 py-1.5">
                <option value="coverage">Coverage</option>
                <option value="junit">Test results</option>
              </select>
            </label>
            <Field label="Commit SHA" name="commit_sha" pattern="[0-9a-fA-F]{7,64}" required />
            <Field label="Report file" name="file" type="file" required />
            <Button disabled={upload.busy}>Upload</Button>
          </form>
          <div className="mt-3"><ErrorNote message={upload.error} /></div>
        </Card>
      )}

      <Card title="Incidents">
        {incidents.data?.length === 0 && <Empty>None recorded.</Empty>}
        <ul className="mb-4 divide-y divide-line text-sm">
          {incidents.data?.map((item) => (
            <li key={item.id} className="py-2">
              <span className="font-medium">{item.title}</span>
              <span className="block text-xs text-muted">{item.occurred_on}: {item.files.join(", ")}</span>
            </li>
          ))}
        </ul>
        {can("member") && (
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) =>
              submit(
                event,
                incident,
                (form) =>
                  api(`/repositories/${id}/incidents`, {
                    json: {
                      title: form.get("title"),
                      occurred_on: form.get("occurred_on"),
                      files: String(form.get("files")).split(",").map((f) => f.trim()).filter(Boolean),
                    },
                  }),
                incidents.reload,
              )
            }
          >
            <Field label="What happened" name="title" required />
            <Field label="Date" name="occurred_on" type="date" required />
            <Field label="Files, comma separated" name="files" required />
            <Button secondary disabled={incident.busy}>Record</Button>
          </form>
        )}
        <div className="mt-3"><ErrorNote message={incident.error} /></div>
      </Card>

      {can("admin") && (
        <Card title="Critical paths">
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) => {
              event.preventDefault();
              const text = String(new FormData(event.currentTarget).get("paths"));
              settings.run(async () => {
                await api(`/repositories/${id}`, {
                  method: "PATCH",
                  json: { critical_paths: text.split(",").map((p) => p.trim()).filter(Boolean) },
                });
                repository.reload();
              });
            }}
          >
            <Field
              label="Patterns scored as most critical, comma separated"
              name="paths"
              defaultValue={repo.critical_paths.join(", ")}
              placeholder="app/payments/*"
            />
            <Button secondary disabled={settings.busy}>Save</Button>
          </form>
          <div className="mt-3"><ErrorNote message={settings.error} /></div>
        </Card>
      )}
    </>
  );
}
