// Server only. What the owner needs to know in the logs when the app starts.
import { address, getOwner, isLocal, setupLink } from "./owner";

export async function announce() {
  if (isLocal()) return;
  if (address().protocol !== "https:") {
    console.error(
      `BETTER_AUTH_URL is ${address().origin}. On a server it must start with https://, or passwords can be read on the way.`,
    );
    process.exit(1);
  }
  try {
    if ((await getOwner())?.password) return;
    console.log(
      `\n  Set up your office. This link works once:\n\n  ${await setupLink()}\n`,
    );
  } catch (error) {
    console.error("Could not make the setup link:", error);
  }
}
