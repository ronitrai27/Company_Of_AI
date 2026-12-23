"use client";

import { useRouter } from "next/navigation";
import {
  type ComponentProps,
  type FormEvent,
  useEffect,
  useState,
  useTransition,
} from "react";
import { toast } from "sonner";
import { AikyaLogo } from "@/modules/brand/AikyaMark";
import { authClient } from "./client";
import { AUTH_TOAST, callbackUrl, errorMessage } from "./flow";
import { GoogleIcon, GuestIcon } from "./icons";

type Mode = "signup" | "login";

const COPY = {
  signup: {
    title: "Sign up",
    intro: "Create your Aikya account and put your team of agents to work.",
    password: "Create password",
    submit: "Create account",
    question: "Already have an account?",
    other: "Log in",
  },
  login: {
    title: "Log in",
    intro: "Your team has been busy. Come see what got done.",
    password: "Enter password",
    submit: "Log in",
    question: "New to Aikya?",
    other: "Sign up",
  },
} as const;

const focusRing =
  "outline-none focus-visible:ring-2 focus-visible:ring-[#ffab84]";

/** Every way in ends at /auth/callback, which shows the success toast and opens the office. */
export default function AuthForm({ error }: { error?: string }) {
  const router = useRouter();
  const [busy, startTransition] = useTransition();
  const [mode, setMode] = useState<Mode>("signup");
  const copy = COPY[mode];
  const signingUp = mode === "signup";

  // Google sends people back here with ?error=... when something goes wrong
  useEffect(() => {
    if (error) toast.error(errorMessage(error), { id: AUTH_TOAST });
  }, [error]);

  /** Shows the loading toast, runs one auth call, then moves on or shows what went wrong. */
  function run(
    loading: string,
    call: () => Promise<{ error: { code?: string } | null }>,
    next?: string,
  ) {
    startTransition(async () => {
      toast.loading(loading, { id: AUTH_TOAST });
      const result = await call().catch(() => ({ error: { code: "OFFLINE" } }));
      if (result.error) {
        toast.error(errorMessage(result.error.code), { id: AUTH_TOAST });
      } else if (next) {
        router.push(next);
      }
    });
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const email = String(data.get("email"));
    const password = String(data.get("password"));

    if (signingUp) {
      const name = email.split("@")[0];
      run(
        "Creating your account…",
        () => authClient.signUp.email({ email, password, name }),
        callbackUrl("signup"),
      );
    } else {
      run(
        "Logging you in…",
        () => authClient.signIn.email({ email, password }),
        callbackUrl("login"),
      );
    }
  }

  // Google takes over the page and comes back on its own, so there is no `next` here
  function google() {
    run("Opening Google…", () =>
      authClient.signIn.social({
        provider: "google",
        callbackURL: callbackUrl("login"),
        newUserCallbackURL: callbackUrl("signup"),
        errorCallbackURL: "/auth",
      }),
    );
  }

  function guest() {
    run(
      "Setting up a guest office…",
      () => authClient.signIn.anonymous(),
      callbackUrl("guest"),
    );
  }

  return (
    <div className="mx-auto flex w-full max-w-[416px] flex-1 flex-col">
      <AikyaLogo className="self-start text-[19px]" />

      <div className="@container mt-10 lg:mt-auto lg:pt-[clamp(1.5rem,5dvh,3rem)]">
        <h1 className="text-2xl font-medium tracking-tight">{copy.title}</h1>
        <p className="mt-2 text-sm leading-relaxed text-pretty text-white/60">
          {copy.intro}
        </p>

        <form onSubmit={submit} className="mt-6 flex flex-col gap-4">
          <Field
            label="Email"
            name="email"
            type="email"
            placeholder="Enter email"
            autoComplete="email"
          />
          <Field
            // a fresh input per mode, so a half-typed new password is not reused as the old one
            key={mode}
            label="Password"
            name="password"
            type="password"
            placeholder={copy.password}
            autoComplete={signingUp ? "new-password" : "current-password"}
            minLength={signingUp ? 8 : undefined}
          />

          {signingUp && (
            <label className="flex w-fit cursor-pointer items-center gap-2.5 py-1 text-[13px] text-white/80">
              <input
                type="checkbox"
                name="terms"
                required
                className={`size-4 shrink-0 cursor-pointer appearance-none rounded-[4px] bg-white/15 bg-center bg-no-repeat checked:bg-white checked:bg-[url("data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'%20viewBox='0%200%2016%2016'%20fill='none'%20stroke='%2317131f'%20stroke-width='2.2'%20stroke-linecap='round'%20stroke-linejoin='round'%3E%3Cpath%20d='M4%208.4l2.6%202.6L12%205.4'/%3E%3C/svg%3E")] ${focusRing}`}
              />
              I agree to the Terms & Privacy Policy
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

        <div className="my-[clamp(1rem,2.6dvh,1.5rem)] flex items-center gap-4 text-[13px] text-white/60 before:h-px before:flex-1 before:bg-white/12 after:h-px after:flex-1 after:bg-white/12">
          or
        </div>

        <div className="grid gap-3 @min-[380px]:grid-cols-2">
          <OtherWay onClick={google} disabled={busy}>
            <GoogleIcon />
            Continue with Google
          </OtherWay>
          <OtherWay onClick={guest} disabled={busy}>
            <GuestIcon />
            Continue as Guest
          </OtherWay>
        </div>

        <p className="mt-[clamp(1.25rem,3.2dvh,2rem)] text-center text-sm text-white/80">
          {copy.question}{" "}
          <button
            type="button"
            onClick={() => setMode(signingUp ? "login" : "signup")}
            className={`cursor-pointer rounded-sm font-medium text-[#ff9c70] underline underline-offset-4 hover:text-[#ffb795] ${focusRing}`}
          >
            {copy.other}
          </button>
        </p>
      </div>
    </div>
  );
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

function OtherWay(props: ComponentProps<"button">) {
  return (
    <button
      type="button"
      {...props}
      className={`flex h-11 cursor-pointer items-center justify-center gap-2.5 rounded-xl bg-white/7 px-3 text-[13px] font-medium whitespace-nowrap transition-colors hover:bg-white/12 disabled:cursor-wait disabled:opacity-60 ${focusRing}`}
    />
  );
}
