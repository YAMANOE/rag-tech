/** @type {import('next').NextConfig} */
const nextConfig = {
  // Allow images from gov-related placeholder domains
  images: {
    remotePatterns: [
      { protocol: "https", hostname: "ui-avatars.com" },
    ],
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
