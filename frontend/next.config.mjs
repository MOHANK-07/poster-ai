/** @type {import('next').NextConfig} */
export default {
  devIndicators: false,
  experimental: { proxyTimeout: 365000, proxyClientMaxBodySize: "15mb" },
  async rewrites() {
    if (process.env.NEXT_PUBLIC_API_URL !== "/") return [];
    return [
      {
        source: "/api/:path*",
        destination: "http://127.0.0.1:8000/api/:path*",
      },
    ];
  },
};
