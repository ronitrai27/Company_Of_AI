// What the user can choose for an agent, and what each one starts with.
// Used by the browser (the sheet) and the server (to check what it is sent).
// Contract: shared/agent-settings.schema.json
import type { AgentId } from "@/modules/office/agents";

/** The first one is the default. "sarvam:" ones are served by Sarvam Token Factory. More can be added in the app. */
export const MODELS = [
  { id: "gpt-6-luna", name: "GPT-6 Luna", note: "Fast and cheap" },
  { id: "gpt-6.2-sol", name: "GPT-6.2 Sol", note: "Everyday work" },
  { id: "gpt-6.1-terra", name: "GPT-6.1 Terra", note: "Writing, computer use" },
  { id: "gpt-6.3-astra", name: "GPT-6.3 Astra", note: "Hardest tasks" },
  { id: "claude-opus-5-6", name: "Claude Opus 5.6", note: "Hardest tasks" },
  { id: "claude-sonnet-5-6", name: "Claude Sonnet 5.6", note: "Everyday work" },
  { id: "claude-haiku-5-5", name: "Claude Haiku 5.5", note: "Fast and cheap" },
  { id: "sarvam:glm5.3", name: "GLM 5.3", note: "Hardest tasks" },
  {
    id: "sarvam:deepseekv4.1-flash-1214",
    name: "DeepSeek V4.1 Flash",
    note: "Fast, everyday work",
  },
  { id: "sarvam:sarvam-105b", name: "Sarvam 105B", note: "Cheapest" },
];

/** A model added in the app: its name at a server that speaks OpenAI's chat format, and the address of that server. */
export type AddedModel = { name: string; url: string };

const NAME = /^[A-Za-z0-9._:/@-]{1,100}$/;
const URL_OF_SERVER = /^https?:\/\/[A-Za-z0-9._:/[\]-]{1,200}$/;

/** Its id says both: "custom:<name>|<url>". */
export const addedId = (m: AddedModel) => `custom:${m.name}|${m.url}`;

export const addedModel = (id: string): AddedModel | null => {
  const [name, url, ...more] = id.replace(/^custom:/, "").split("|");
  return id.startsWith("custom:") &&
    !more.length &&
    NAME.test(name) &&
    URL_OF_SERVER.test(url ?? "")
    ? { name, url }
    : null;
};

/** A few of Sarvam's 200+ bulbul:v4-flash voices: the English ones we checked (2026-12-25). */
export const VOICES = [
  { id: "simran_en_sales", name: "Simran", note: "Female, sales" },
  { id: "simran_en_customer", name: "Simran", note: "Female, support" },
  { id: "aparna_en_companion", name: "Aparna", note: "Female, friendly" },
  { id: "neha_en_customer", name: "Neha", note: "Female, support" },
  { id: "sanchita_en_companion", name: "Sanchita", note: "Female, friendly" },
  { id: "zarina_en_conversation", name: "Zarina", note: "Female, casual" },
  { id: "dev_en_conversational", name: "Dev", note: "Male, casual" },
  { id: "sunny_en_social", name: "Sunny", note: "Male, upbeat" },
  { id: "shubh_enhi_ads", name: "Shubh", note: "Male, Indian mix" },
  { id: "varun_en_ads", name: "Varun", note: "Male, announcer" },
  { id: "rohan_en_recovery", name: "Rohan", note: "Male, calm" },
  { id: "shubh_en_recovery", name: "Shubh", note: "Male, calm" },
];

/** How deep a research goes. The first one is the default. */
export const DEPTHS = [
  { id: "neutral", name: "Neutral", note: "Fewer sources, fast and cheap" },
  { id: "deep", name: "Deep", note: "More parts and sources, slower" },
] as const;
export type Depth = (typeof DEPTHS)[number]["id"];

export const DEFAULT_VOICE: Record<AgentId, string> = {
  rox: "dev_en_conversational",
  riya: "aparna_en_companion",
  sara: "simran_en_sales",
  karan: "sunny_en_social",
};

export const NAME_MAX = 30;
export const INSTRUCTIONS_MAX = 2000;

export type AgentSettings = {
  name: string;
  voice: string;
  /** the conversational model: it talks, answers and decides what a message needs */
  model: string;
  /** the execution model: it does the work. Empty: the conversational model does that too */
  workModel: string;
  instructions: string;
  /** only the Researcher has it */
  depth: Depth;
};

/** A name we can safely put in a sentence: letters (any script), digits, spaces and . ' - */
export const cleanName = (value: unknown) => {
  if (typeof value !== "string") return null;
  const name = value.trim().replace(/\s+/g, " ");
  return name.length <= NAME_MAX && /^[\p{L}\p{M}\p{N} .'-]+$/u.test(name)
    ? name
    : null;
};

export const isVoice = (value: unknown): value is string =>
  VOICES.some((v) => v.id === value);
export const isDepth = (value: unknown): value is Depth =>
  DEPTHS.some((d) => d.id === value);
export const isModel = (value: unknown): value is string =>
  MODELS.some((m) => m.id === value) ||
  (typeof value === "string" && addedModel(value) !== null);

export const modelName = (id: string) =>
  MODELS.find((m) => m.id === id)?.name ?? addedModel(id)?.name ?? id;
