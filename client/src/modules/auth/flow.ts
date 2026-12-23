/** One id for every auth toast, so "Creating your account…" turns into "You're signed up". */
export const AUTH_TOAST = "auth";

/** Where people land once they are in. */
export const HOME = "/home";

const WELCOME = {
  signup: "You're signed up. Welcome to Aikya!",
  login: "You're logged in. Welcome back!",
  guest: "You're in as a guest. Sign up any time to keep your work.",
  session: "Session found. Taking you to your office…",
};

type From = keyof typeof WELCOME;

/** `from` comes out of the URL, so it can be anything. */
export const welcomeMessage = (from: unknown) =>
  Object.hasOwn(WELCOME, String(from)) ? WELCOME[from as From] : WELCOME.login;

export const callbackUrl = (from: From) => `/auth/callback?from=${from}`;

// Codes come from Better Auth. Its Google errors are lower case, the rest upper case.
const ERRORS: Record<string, string> = {
  USER_ALREADY_EXISTS_USE_ANOTHER_EMAIL:
    "That email already has an account. Log in instead.",
  INVALID_EMAIL_OR_PASSWORD: "Wrong email or password. Try again.",
  PASSWORD_TOO_SHORT: "Use at least 8 characters for your password.",
  PROVIDER_NOT_FOUND: "Google login isn't set up on this server yet.",
  ANONYMOUS_USERS_CANNOT_SIGN_IN_AGAIN_ANONYMOUSLY:
    "You're already in as a guest. Sign up to keep your work.",
  ACCOUNT_NOT_LINKED:
    "That email already has a password. Log in with it instead of Google.",
  ACCESS_DENIED: "Google login was cancelled.",
  NO_SESSION: "Your login didn't finish. Try again.",
  OFFLINE: "Can't reach the server. Check your connection and try again.",
};

export const errorMessage = (code = "") =>
  ERRORS[code.toUpperCase()] ?? "Something went wrong. Try again.";
