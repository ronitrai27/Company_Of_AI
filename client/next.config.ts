import { existsSync } from "node:fs";
import type { NextConfig } from "next";

// All secrets live in one .env at the repo root. On AWS there is no file: they are real env variables.
if (existsSync("../.env")) process.loadEnvFile("../.env");

const nextConfig: NextConfig = {
  // 90 is for the auth page's sunset: soft skies show bands at the default 75
  images: { qualities: [75, 90] },
  // bottom left is where the sidebar shows who is logged in
  devIndicators: { position: "bottom-right" },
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
