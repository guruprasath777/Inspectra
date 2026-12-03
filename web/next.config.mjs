/** @type {import('next').NextConfig} */
const nextConfig = {
  // Static export so `npm run build` emits web/out, which api/server.py
  // serves directly — production is one Python process, no Node runtime.
  output: "export",
  distDir: ".next",
  images: { unoptimized: true },
  trailingSlash: true,
};

export default nextConfig;
