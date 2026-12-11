"use client";

import Link from "next/link";
import type { FormEvent } from "react";

import { api } from "@/lib/api";
import { useAction } from "@/lib/hooks";

import { Logo } from "./Logo";
import { Tilt } from "./Tilt";
import { Button, ErrorNote, Field } from "./ui";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { run, error, busy } = useAction();
  const register = mode === "register";

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget));
    run(async () => {
      await api(`/auth/${mode}`, { json: values });
      // A full load starts the signed-in pages with clean state.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/dashboard");
    });
  };

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center gap-6 px-6 py-16">
      <Link href="/" className="self-center">
        <Logo />
      </Link>
      <Tilt className="enter flex flex-col gap-5 p-8">
      <h1 className="gradient-text text-3xl font-semibold">{register ? "Create an account" : "Sign in"}</h1>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <Field label="Email" name="email" type="email" autoComplete="email" required />
        <Field
          label={register ? "Password (10 characters or more)" : "Password"}
          name="password"
          type="password"
          autoComplete={register ? "new-password" : "current-password"}
          minLength={register ? 10 : undefined}
          required
        />
        {register && <Field label="Organization name" name="organization_name" required />}
        <ErrorNote message={error} />
        <Button disabled={busy}>{register ? "Create account" : "Sign in"}</Button>
      </form>
      <p className="text-sm text-muted">
        {register ? "Already have an account? " : "New here? "}
        <Link href={register ? "/login" : "/register"} className="underline underline-offset-4">
          {register ? "Sign in" : "Create an account"}
        </Link>
      </p>
      </Tilt>
    </main>
  );
}
