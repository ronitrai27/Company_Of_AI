import { existsSync } from "node:fs";
import type { NextConfig } from "next";

// All secrets live in one .env at the repo root. On AWS there is no file: they are real env variables.
if (existsSync("../.env")) process.loadEnvFile("../.env");

const nextConfig: NextConfig = {
  // Our pictures are small WebP files already. Making them again for every size only made people wait
  images: { unoptimized: true },
  // The browser keeps them for a day, then shows the old one while it looks for a new one
  headers: async () => [
    {
      source: "/:all*(webp|svg)",
      headers: [
        {
          key: "Cache-Control",
          value: "public, max-age=86400, stale-while-revalidate=604800",
        },
      ],
    },
  ],
  // every corner is in use, and it would cover the send button. Errors still show
  devIndicators: false,
  experimental: {
    agentFeedback: true,
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
