import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // 90 is for the auth page's sunset: soft skies show bands at the default 75
  images: { qualities: [75, 90] },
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
