// What a file in the Vault looks like, and the rules for one. Every kind keeps its text as Markdown (make.ts), but .csv is CSV. Contract: shared/vault-file.schema.json
export type VaultFile = {
  name: string;
  content: string;
  /** when it was last saved, to the millisecond */
  updatedAt: string;
};

/** What the founder told us about the company. Every agent reads this one. */
export const COMPANY_INFO = "company-info.md";

export const MAX_CONTENT = 200_000;

export function parseVaultFile(value: unknown): VaultFile | null {
  if (!value || typeof value !== "object") return null;
  const { name, content, updatedAt } = value as Record<string, unknown>;
  if (
    typeof name !== "string" ||
    !/^[a-z0-9][a-z0-9-]{0,60}\.(md|txt|pdf|docx|csv)$/.test(name)
  )
    return null;
  if (typeof content !== "string" || !content.trim()) return null;
  if (content.length > MAX_CONTENT || content.includes("\0")) return null;
  if (typeof updatedAt !== "string" || Number.isNaN(Date.parse(updatedAt)))
    return null;
  return { name, content, updatedAt };
}
