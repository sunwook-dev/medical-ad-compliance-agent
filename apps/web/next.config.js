/** @type {import('next').NextConfig} */
const nextConfig = {
  // Silence the FastAPI server's self-signed cert in dev (if HTTPS)
  experimental: {},
};

module.exports = nextConfig;
