"use client";

import { useRouter } from "next/navigation";
import {
  type ComponentProps,
  type FormEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
  useTransition,
} from "react";
import { toast } from "sonner";
import { AikyaLogo } from "@/modules/brand/AikyaMark";
import { enter, setUp } from "./client";
import { AUTH_TOAST, callbackUrl, errorMessage } from "./flow";

/**
 * What the page is for right now (decided in auth/page.tsx):
 * `setup`: nobody owns this office yet. `login`: it has a password. `open`: on your own computer, no password.
 */
export type Door =
  | { mode: "setup"; onServer: boolean; code: string }
  | { mode: "login"; name: string }
  | { mode: "open"; name: string };

const focusRing =
  "outline-none focus-visible:ring-2 focus-visible:ring-[#ffab84]";

/** Every way in ends at /auth/callback, which shows the success toast and opens the office. */
export default function AuthForm({
  door,
  error,
  loggedOut,
}: {
  door: Door;
  error?: string;
  /** just logged out: wait for a click, also when there is no password */
  loggedOut?: boolean;
}) {
  const router = useRouter();
  const [busy, startTransition] = useTransition();
  const [skipped, setSkipped] = useState(false); // no password, on your own computer
  const copy = copyFor(door);

  useEffect(() => {
    if (error) toast.error(errorMessage(error), { id: AUTH_TOAST });
  }, [error]);

  /** Shows the loading toast, runs one auth call, then moves on or shows what went wrong. */
  const run = useCallback(
    (
      loading: string,
      call: () => Promise<{ error: { code?: string } | null }>,
      next: string,
    ) =>
      startTransition(async () => {
        toast.loading(loading, { id: AUTH_TOAST });
        const result = await call().catch(() => ({
          error: { code: "OFFLINE" },
        }));
        if (result.error)
          toast.error(errorMessage(result.error.code), { id: AUTH_TOAST });
        else router.push(next);
      }),
    [router],
  );

  const open = useCallback(
    (password = "") =>
      run("Opening your office…", () => enter(password), callbackUrl("login")),
    [run],
  );

  // On your own computer without a password there is nothing to ask. The button stays for a second try.
  const opened = useRef(false);
  useEffect(() => {
    if (door.mode !== "open" || error || loggedOut || opened.current) return;
    opened.current = true;
    open();
  }, [door.mode, error, loggedOut, open]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? "");
    if (door.mode !== "setup") return open(text("password"));
    run(
      "Setting up your office…",
      () =>
        setUp({
          name: text("name"),
          password: skipped ? "" : text("password"),
          code: door.code || text("code"),
        }),
      callbackUrl("setup"),
    );
  }

  return (
    <div className="mx-auto flex w-full max-w-[416px] flex-1 flex-col">
      <AikyaLogo className="self-start text-[19px]" />

      <div className="my-10 lg:my-auto">
        <h1 className="text-2xl font-medium tracking-tight text-balance [overflow-wrap:anywhere]">
          {copy.title}
        </h1>
        <p className="mt-2 text-sm leading-relaxed text-pretty text-white/60">
          {copy.intro}
        </p>

        <form onSubmit={submit} className="mt-6 flex flex-col gap-4">
          {door.mode === "setup" && door.onServer && !door.code && (
            <Field
              label="Setup code"
              name="code"
              placeholder="Setup code from the server's logs"
              autoComplete="one-time-code"
              spellCheck={false}
            />
          )}
          {door.mode === "setup" && (
            <Field
              label="Your name"
              name="name"
              placeholder="Your name"
              autoComplete="name"
              maxLength={60}
            />
          )}
          {/* Password managers want a user name next to the password */}
          {door.mode === "login" && (
            <input
              type="text"
              name="username"
              autoComplete="username"
              value={door.name}
              readOnly
              hidden
            />
          )}
          {door.mode !== "open" && !skipped && (
            <Field
              label="Password"
              name="password"
              type="password"
              placeholder={
                door.mode === "setup"
                  ? "Password, 10+ characters"
                  : "Enter password"
              }
              autoComplete={
                door.mode === "setup" ? "new-password" : "current-password"
              }
              minLength={door.mode === "setup" ? 10 : undefined}
              maxLength={128}
            />
          )}

          {door.mode === "setup" && !door.onServer && (
            <label className="flex w-fit cursor-pointer items-center gap-2.5 py-1 text-[13px] text-white/80">
              <input
                type="checkbox"
                checked={skipped}
                onChange={(e) => setSkipped(e.target.checked)}
                className={`size-4 shrink-0 cursor-pointer appearance-none rounded-[4px] bg-white/15 bg-center bg-no-repeat checked:bg-white checked:bg-[url("data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'%20viewBox='0%200%2016%2016'%20fill='none'%20stroke='%2317131f'%20stroke-width='2.2'%20stroke-linecap='round'%20stroke-linejoin='round'%3E%3Cpath%20d='M4%208.4l2.6%202.6L12%205.4'/%3E%3C/svg%3E")] ${focusRing}`}
              />
              Skip the password on this computer
            </label>
          )}

          <button
            type="submit"
            disabled={busy}
            className={`mt-1 h-11 cursor-pointer rounded-xl bg-white text-sm font-medium text-[#17131f] transition-colors hover:bg-[#ffe9dc] disabled:cursor-wait disabled:opacity-60 focus-visible:ring-offset-2 focus-visible:ring-offset-[#17131f] ${focusRing}`}
          >
            {copy.submit}
          </button>
        </form>

        {door.mode === "login" && (
          <details className="mt-6 text-sm text-white/80">
            <summary
              className={`w-fit cursor-pointer rounded-sm font-medium text-[#ff9c70] underline underline-offset-4 hover:text-[#ffb795] ${focusRing} list-none [&::-webkit-details-marker]:hidden`}
            >
              Forgot your password?
            </summary>
            <p className="mt-3 leading-relaxed text-white/70">
              Run this where Aikya is installed, then follow what it prints:
            </p>
            <code className="mt-2 block rounded-xl bg-white/7 px-4 py-3 font-mono text-xs leading-relaxed break-words select-all">
              docker compose exec web node scripts/reset-password.mjs
            </code>
          </details>
        )}
      </div>
    </div>
  );
}

function copyFor(door: Door) {
  if (door.mode === "setup")
    return {
      title: "Make this office yours",
      intro: "You run Aikya yourself, so it has one owner: you.",
      submit: "Open my office",
    };
  return {
    title: `Welcome back, ${door.name}`,
    intro: "Your team is waiting for you.",
    submit: door.mode === "login" ? "Log in" : "Open my office",
  };
}

function Field({
  label,
  ...input
}: { label: string } & ComponentProps<"input">) {
  return (
    <label>
      <span className="sr-only">{label}</span>
      <input
        required
        {...input}
        className={`h-11 w-full rounded-xl bg-white/7 px-4 text-base text-white transition-colors placeholder:text-white/65 hover:bg-white/10 autofill:shadow-[inset_0_0_0_100px_#2a2534] autofill:[-webkit-text-fill-color:#fff] sm:text-sm ${focusRing}`}
      />
    </label>
  );
}
