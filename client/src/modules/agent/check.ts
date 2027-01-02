// Server only. A model is added only if it can call a tool, answer in JSON and read a long prompt. Without these the
// agents can't work, and it is better said here than in the middle of a task.
import { keyName } from "./models";
import type { AddedModel } from "./options";

const WAIT_MS = 180_000; // a model on your own computer can be slow to start
const LINES = 2600; // about 25,000 tokens: our longest everyday prompts

type Message = { role: string; content: string };
type Reply = {
  content?: string | null;
  tool_calls?: { function: { name: string; arguments: string } }[];
};

async function ask(
  { name, url }: AddedModel,
  messages: Message[],
  more: object = {},
) {
  const res = await fetch(`${url.replace(/\/$/, "")}/chat/completions`, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      authorization: `Bearer ${process.env[keyName(url)] || "none"}`,
    },
    redirect: "error", // the key must not follow to another address
    body: JSON.stringify({
      model: name,
      messages,
      max_tokens: 2000,
      ...more,
    }),
    signal: AbortSignal.timeout(WAIT_MS),
  });
  if (!res.ok)
    throw new Error(`${res.status} ${(await res.text()).slice(0, 200)}`);
  const reply: Reply = (await res.json()).choices[0].message;
  return reply;
}

/** The object in an answer, whatever the model put around it. Null if there is none. */
const objectIn = (text: string) => {
  const clean = text.replace(/^[\s\S]*?<\/think>/, "");
  try {
    return JSON.parse(
      clean.slice(clean.indexOf("{"), clean.lastIndexOf("}") + 1),
    );
  } catch {
    return null;
  }
};

async function callsTools(model: AddedModel) {
  const reply = await ask(
    model,
    [{ role: "user", content: "What is the weather in Pune? Use the tool." }],
    {
      tools: [
        {
          type: "function",
          function: {
            name: "get_weather",
            description: "The weather of a city, now",
            parameters: {
              type: "object",
              properties: { city: { type: "string" } },
              required: ["city"],
            },
          },
        },
      ],
    },
  );
  const call = reply.tool_calls?.[0]?.function;
  return (
    call?.name === "get_weather" &&
    typeof objectIn(call.arguments)?.city === "string"
  );
}

async function answersInJson(model: AddedModel) {
  const schema = {
    type: "object",
    properties: { city: { type: "string" }, count: { type: "integer" } },
    required: ["city", "count"],
    additionalProperties: false,
  };
  const reply = await ask(
    model,
    [
      { role: "user", content: "The city is Pune and the count is 3." },
      {
        role: "user",
        content: `Answer with only a JSON object that follows this JSON schema:\n${JSON.stringify(schema)}`,
      },
    ],
    {
      response_format: {
        type: "json_schema",
        json_schema: { name: "answer", schema, strict: true },
      },
    },
  );
  const found = objectIn(reply.content ?? "");
  return typeof found?.city === "string" && typeof found?.count === "number";
}

/** A server with a short context drops the start of a long prompt without saying so: Ollama does. */
async function readsLongPrompts(model: AddedModel) {
  const word = `LANTERN${Math.floor(Math.random() * 9000) + 1000}`;
  const filler = Array.from(
    { length: LINES },
    (_, i) => `Note ${i + 1}: the office lights are on.`,
  ).join("\n");
  const reply = await ask(model, [
    { role: "user", content: `The secret word is ${word}. Remember it.` },
    { role: "assistant", content: "I will." },
    { role: "user", content: `${filler}\n\nWhat is the secret word?` },
  ]);
  return (reply.content ?? "").includes(word);
}

/** Why this model can't be added. Empty: it can. */
export async function cantUse(model: AddedModel): Promise<string> {
  const { name } = model;
  try {
    if (!(await callsTools(model))) return `${name} can't call tools.`;
    if (!(await answersInJson(model))) return `${name} can't answer in JSON.`;
    if (!(await readsLongPrompts(model)))
      return `${name} can't read long prompts. Raise its context to at least 32,000.`;
  } catch (error) {
    const said = error instanceof Error ? error.message : String(error);
    return `${name} could not be checked: ${said}`;
  }
  return "";
}
