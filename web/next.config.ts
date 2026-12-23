import type { NextConfig } from "next";

const dev = process.env.NODE_ENV !== "production";
// Where the Python API is when this server is not Vercel (there, vercel.json routes /api to the Python function).
const api = process.env.HORUS_API_URL ?? "http://127.0.0.1:8000";

// Next writes its bootstrap data in inline scripts and these pages are static, so 'unsafe-inline' cannot be avoided for
// scripts. The only HTML inserted is KaTeX's own, which escapes its input.
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "font-src 'self'",
  `connect-src 'self'${dev ? " ws:" : ""}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const config: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  turbopack: { root: import.meta.dirname },
  async rewrites() {
    return process.env.VERCEL ? [] : [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
  async redirects() {
    return [{ source: "/agents", destination: "/network", permanent: false }];
  },
  async headers() {
    return [
      {
        source: "/((?!api/).*)",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
        ],
      },
    ];
  },
};

export default config;
