import type { NextConfig } from "next";

// The browser only talks to this server; it forwards API calls to the backend,
// so the session cookie stays same-origin and no CORS rules are needed.
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // Cache Components is off: every signed-in page renders in the browser after the
  // account check, so there is nothing to prerender or prefetch.
  output: "standalone",
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        { key: "x-frame-options", value: "DENY" },
        { key: "content-security-policy", value: "frame-ancestors 'none'" },
        { key: "x-content-type-options", value: "nosniff" },
        { key: "referrer-policy", value: "no-referrer" },
      ],
    },
  ],
  rewrites: async () => [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }],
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
