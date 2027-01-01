/** One id for every auth toast, so "Opening your office…" turns into "Welcome back!". */
export const AUTH_TOAST = "auth";

/** Where people land once they are in. */
export const HOME = "/home";

/** Where logging out ends. `out` keeps an office without a password from opening again by itself. */
export const LOGGED_OUT = "/auth?out=1";

const WELCOME = {
  setup: "Your office is ready. Welcome to Aikya!",
  login: "Welcome back!",
  session: "Session found. Taking you to your office…",
};

type From = keyof typeof WELCOME;

/** `from` comes out of the URL, so it can be anything. */
export const welcomeMessage = (from: unknown) =>
  Object.hasOwn(WELCOME, String(from)) ? WELCOME[from as From] : WELCOME.login;

export const callbackUrl = (from: From) => `/auth/callback?from=${from}`;

// The codes come from plugin.ts
const ERRORS: Record<string, string> = {
  WRONG_PASSWORD: "Wrong password. Try again.",
  WRONG_CODE:
    "That setup code doesn't work. Use the newest link in the server's logs.",
  PASSWORD_TOO_SHORT: "Use at least 10 characters for your password.",
  TOO_MANY_TRIES: "Too many tries. Wait a little, then try again.",
  ALREADY_SET_UP: "This office already has an owner. Reload to log in.",
  NOT_SET_UP: "This office isn't set up yet. Reload the page.",
  WRONG_ADDRESS:
    "This isn't the address in BETTER_AUTH_URL. Open that one, or change the setting.",
  NO_SESSION: "Your login didn't finish. Try again.",
  OFFLINE: "Can't reach the server. Check your connection and try again.",
};

export const errorMessage = (code = "") =>
  ERRORS[code.toUpperCase()] ?? "Something went wrong. Try again.";
