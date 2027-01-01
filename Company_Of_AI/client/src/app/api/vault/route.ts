// GET: the files in this user's Vault. PUT: save one of them after an edit.
import { owner } from "@/modules/auth/session";
import { parseVaultFile } from "@/modules/vault/files";
import { listFiles, updateFile } from "@/modules/vault/server";

export async function GET() {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });
  return Response.json(await listFiles(me));
}

export async function PUT(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const file = parseVaultFile(await request.json().catch(() => null));
  if (!file) return new Response("invalid file", { status: 400 });

  const saved = await updateFile(me, file);
  if (!saved) return new Response("the file has changed", { status: 409 });
  return Response.json(saved);
}
