import { anonymousClient, jwtClient } from "better-auth/client/plugins";
import { createAuthClient } from "better-auth/react";

/** Browser side of login. `authClient.token()` gives the short-lived token for the Rust gateway. */
export const authClient = createAuthClient({
  plugins: [anonymousClient(), jwtClient()],
});
