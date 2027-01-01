/** Runs once when the server starts: on a server without an owner yet, prints the link to set it up. */
export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  const { announce } = await import("@/modules/auth/announce");
  await announce();
}
