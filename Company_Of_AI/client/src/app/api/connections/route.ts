// GET: the apps this company has connected.
import { answer, listConnections } from "@/modules/connections/server";

export const GET = () =>
  answer(async (me) => Response.json(await listConnections(me.tenantId)));
