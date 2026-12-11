"use client";

import Link from "next/link";
import type { FormEvent } from "react";

import { useWorkspace } from "@/components/AppShell";
import { Tilt } from "@/components/Tilt";
import { Button, Card, Empty, ErrorNote, Field, Loading } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import type { Repository } from "@/lib/types";

export default function RepositoriesPage() {
  const { organization, can } = useWorkspace();
  const { data, error, reload } = useLoad<Repository[]>(
    `/repositories?organization_id=${organization.id}`,
  );
  const connect = useAction();

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const full_name = String(new FormData(form).get("full_name"));
    const done = await connect.run(() =>
      api("/repositories/connect", { json: { organization_id: organization.id, full_name } }),
    );
    if (done) {
      form.reset();
      reload();
    }
  };

  return (
    <>
      <h1 className="gradient-text enter text-4xl font-semibold tracking-tight">Repositories</h1>
      <ErrorNote message={error} />
      <Card title="Connected">
        {!data ? (
          !error && <Loading />
        ) : data.length === 0 ? (
          <Empty>No repositories yet.</Empty>
        ) : (
          <ul className="grid gap-4 sm:grid-cols-2">
            {data.map((repository) => (
              <li key={repository.id}>
                <Tilt>
                  <Link href={`/repositories/${repository.id}`} className="block p-5">
                    <span className="block font-mono text-lg">{repository.full_name}</span>
                    <span className="mt-2 block text-xs text-muted">
                      {repository.is_demo ? "Demo data" : "Connected to GitHub"}
                    </span>
                  </Link>
                </Tilt>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {can("admin") && (
        <Card title="Connect a GitHub repository">
          <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
            <Field label="Owner and name" name="full_name" placeholder="owner/repository" required />
            <Button disabled={connect.busy}>{connect.busy ? "Connecting…" : "Connect"}</Button>
          </form>
          <div className="mt-3"><ErrorNote message={connect.error} /></div>
        </Card>
      )}
    </>
  );
}
