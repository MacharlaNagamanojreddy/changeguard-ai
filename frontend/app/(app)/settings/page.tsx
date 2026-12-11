"use client";

import type { FormEvent } from "react";

import { useWorkspace } from "@/components/AppShell";
import { Button, Card, ErrorNote, Field, Loading } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import type { Role } from "@/lib/types";

type Member = { user_id: number; email: string; role: Role };
type GitHub = {
  app_configured: boolean;
  server_token: boolean;
  installations: { account: string; repositories: number }[];
};
type Log = { id: number; action: string; user: string | null; detail: object; created_at: string };

export default function SettingsPage() {
  const { organization, can } = useWorkspace();
  const base = `/organizations/${organization.id}/members`;
  const members = useLoad<Member[]>(base);
  const logs = useLoad<Log[]>(
    can("admin") ? `/audit-logs?organization_id=${organization.id}` : null,
  );
  const health = useLoad<{ database: string }>("/health/ready");
  const github = useLoad<GitHub>(`/github/status?organization_id=${organization.id}`);
  const action = useAction();

  const change = (request: () => Promise<unknown>) =>
    action.run(async () => {
      await request();
      members.reload();
      logs.reload();
    });

  const add = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget));
    change(() => api(base, { json: values }));
  };

  return (
    <>
      <h1 className="gradient-text enter text-4xl font-semibold tracking-tight">Settings</h1>
      <ErrorNote message={action.error ?? members.error} />
      <Card title={`Members of ${organization.name}`}>
        {!members.data && <Loading />}
        <ul className="divide-y divide-line text-sm">
          {members.data?.map((member) => (
            <li key={member.user_id} className="flex items-center gap-3 py-2">
              <span className="flex-1">{member.email}</span>
              <span className="text-muted">{member.role}</span>
              {can("admin") && (
                <Button
                  secondary
                  onClick={() => {
                    if (window.confirm(`Remove ${member.email} from ${organization.name}?`)) {
                      change(() => api(`${base}/${member.user_id}`, { method: "DELETE" }));
                    }
                  }}
                >
                  Remove
                </Button>
              )}
            </li>
          ))}
        </ul>
        {can("admin") && (
          <form onSubmit={add} className="mt-4 flex flex-wrap items-end gap-3">
            <Field label="Email of a registered user" name="email" type="email" required />
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted">Role</span>
              <select name="role" defaultValue="member" className="rounded-lg border border-line bg-surface px-3 py-1.5">
                {["viewer", "member", "admin", "owner"].map((role) => <option key={role}>{role}</option>)}
              </select>
            </label>
            <Button disabled={action.busy}>Add or change</Button>
          </form>
        )}
      </Card>
      <Card title="GitHub">
        {github.data && (
          <div className="flex flex-col items-start gap-3 text-sm">
            {github.data.installations.map((item) => (
              <p key={item.account}>
                <strong>{item.account}</strong>: {item.repositories} repositories linked
              </p>
            ))}
            {github.data.app_configured ? (
              can("admin") && (
                <Button
                  disabled={action.busy}
                  onClick={() =>
                    action.run(async () => {
                      const { url } = await api<{ url: string }>(
                        `/github/install?organization_id=${organization.id}`,
                      );
                      window.location.assign(url);
                    })
                  }
                >
                  Sign in with the GitHub App
                </Button>
              )
            ) : (
              <p className="text-muted">
                No GitHub App is configured on this server, so public repositories are read with
                {github.data.server_token ? " the server token." : "out a token."}
              </p>
            )}
          </div>
        )}
        <ErrorNote message={github.error} />
      </Card>
      <Card title="System">
        <p className="text-sm">
          API and database:{" "}
          {health.data ? "connected" : health.error ? "database unavailable" : "checking…"}
        </p>
      </Card>
      {can("admin") && (
        <Card title="Audit history">
          <ul className="max-h-96 divide-y divide-line overflow-y-auto text-sm">
            {logs.data?.map((log) => (
              <li key={log.id} className="flex flex-wrap gap-x-3 py-1.5">
                <span className="text-muted">{new Date(log.created_at).toLocaleString()}</span>
                <span className="font-mono">{log.action}</span>
                <span>{log.user ?? "webhook"}</span>
                <span className="w-full break-all text-xs text-muted">{JSON.stringify(log.detail)}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
