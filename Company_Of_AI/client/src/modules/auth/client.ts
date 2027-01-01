import { jwtClient } from "better-auth/client/plugins";
import { createAuthClient } from "better-auth/react";

/** Browser side of login. `authClient.token()` gives the short-lived token for the Rust gateway. */
export const authClient = createAuthClient({
  plugins: [jwtClient()],
});

type Answer = { error: { code?: string } | null };

export const setUp = (body: {
  name: string;
  password: string;
  code: string;
}): Promise<Answer> =>
  authClient.$fetch("/owner/setup", { method: "POST", body });

export const enter = (password: string): Promise<Answer> =>
  authClient.$fetch("/owner/enter", { method: "POST", body: { password } });
