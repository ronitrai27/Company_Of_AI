// What the user can choose for an agent, and what each one starts with.
// Used by the browser (the sheet) and the server (to check what it is sent).
// Contract: shared/agent-settings.schema.json
import type { AgentId } from "@/modules/office/agents";

/** The first one is the default. */
export const MODELS = [
  { id: "gpt-6-luna", name: "GPT-6 Luna", note: "Fast and cheap" },
  { id: "gpt-6.2-sol", name: "GPT-6.2 Sol", note: "Everyday work" },
  { id: "gpt-6.1-terra", name: "GPT-6.1 Terra", note: "Writing, computer use" },
  { id: "gpt-6.3-astra", name: "GPT-6.3 Astra", note: "Hardest tasks" },
  { id: "gpt-5.4-mini", name: "GPT-5.4 mini", note: "Older, small" },
];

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
  model: string;
  instructions: string;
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
export const isModel = (value: unknown): value is string =>
  MODELS.some((m) => m.id === value);
