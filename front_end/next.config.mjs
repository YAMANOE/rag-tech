/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  // Allow images from gov-related placeholder domains
  images: {
    remotePatterns: [
      { protocol: "https", hostname: "ui-avatars.com" },
    ],
  },

  async rewrites() {
    const backendOrigin = process.env.API_INTERNAL_ORIGIN || "http://nGQL:8001";
    return [
      {
        source: "/api/v1/stream/:path*",
        destination: `${backendOrigin}/api/v1/stream/:path*`,
      },
    ];
  },

  async redirects() {
    return [
      {
        source:      "/dashboard",
        destination: "/legislation",
        permanent:   true,
      },
    ];
  },
};

export default nextConfig;
