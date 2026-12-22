import type { NextConfig } from "next";
import path from "path";

// The repo root: the dashboard imports its strings from ../../shared, which Turbopack only resolves inside its root
// (the same setup as services/website).
const repoRoot = path.join(__dirname, "../..");

const nextConfig: NextConfig = {
  allowedDevOrigins: [
    "100.118.108.3",
    "100.105.50.101",
    "192.168.0.95",
    "**.ts.net",
    ...(process.env.DASHBOARD_DEV_ORIGINS?.split(",").map((origin) => origin.trim()).filter(Boolean) ?? []),
  ],
  // Server icons, user avatars, default avatars and custom emojis come from Discord's CDN, the only remote image source the dashboard uses.
  images: {
    remotePatterns: [
      { protocol: "https", hostname: "cdn.discordapp.com", pathname: "/icons/**" },
      { protocol: "https", hostname: "cdn.discordapp.com", pathname: "/avatars/**" },
      { protocol: "https", hostname: "cdn.discordapp.com", pathname: "/embed/avatars/**" },
      { protocol: "https", hostname: "cdn.discordapp.com", pathname: "/emojis/**" },
    ],
  },
  outputFileTracingRoot: repoRoot,
  cacheComponents: true,
  partialPrefetching: true,
  reactCompiler: true,
  turbopack: {
    root: repoRoot,
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
