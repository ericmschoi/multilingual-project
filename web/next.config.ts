import type { NextConfig } from "next";

export default {
  // The browser calls the local API directly. A rewrite would keep whole uploads in memory
  // and cut them at 10 MB.
  env: { API_URL: process.env.API_URL ?? "http://127.0.0.1:8000" },
  agentRules: false,
  devIndicators: false,
  poweredByHeader: false,
  turbopack: { root: import.meta.dirname },
  experimental: { agentUpgrade: false },
} satisfies NextConfig;
