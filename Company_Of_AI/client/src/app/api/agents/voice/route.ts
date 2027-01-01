// POST {voice, name}: an mp3 of the agent saying its name, made by Sarvam.
// The sentence is fixed here, so this cannot be used to speak any other text on our key.
import { cleanName, isVoice } from "@/modules/agent/options";
import { owner } from "@/modules/auth/session";

// Both live in this process only: enough for one server, move to Valkey when there are more.
const heard = new Map<string, ArrayBuffer>(); // same voice and name = no second charge
const recent = new Map<string, number[]>(); // tenant -> when it last made new audio
const PER_MINUTE = 20;
const KEEP = 500;

export async function POST(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const body = await request.json().catch(() => null);
  const name = cleanName(body?.name);
  const voice = body?.voice;
  if (!name || !isVoice(voice))
    return new Response("invalid request", { status: 400 });

  const apiKey = process.env.SARVAM_API_KEY?.trim();
  if (!apiKey)
    return new Response("voice previews are not configured", { status: 503 });

  const key = `${voice}/${name}`;
  let audio = heard.get(key);
  if (!audio) {
    const now = Date.now();
    const calls = (recent.get(me.tenantId) ?? []).filter(
      (t) => now - t < 60_000,
    );
    if (calls.length >= PER_MINUTE)
      return new Response("too many voice previews", { status: 429 });
    recent.set(me.tenantId, [...calls, now]);

    const res = await fetch("https://api.sarvam.ai/text-to-speech", {
      method: "POST",
      headers: {
        "api-subscription-key": apiKey,
        "content-type": "application/json",
      },
      body: JSON.stringify({
        text: `Hello, my name is ${name}.`,
        language_code: "en-IN",
        model: "bulbul:v4-flash",
        speaker: voice,
        output_audio_codec: "mp3",
      }),
      signal: AbortSignal.timeout(15_000),
    }).catch(() => null);
    const data = res?.ok ? await res.json() : null;
    if (!data?.audios?.[0]) {
      console.error("Sarvam TTS failed", res?.status);
      return new Response("voice service failed", { status: 502 });
    }
    audio = Uint8Array.from(Buffer.from(data.audios[0], "base64")).buffer;
    if (heard.size >= KEEP) heard.delete(heard.keys().next().value ?? ""); // the oldest
    heard.set(key, audio);
  }
  return new Response(audio, { headers: { "content-type": "audio/mpeg" } });
}
