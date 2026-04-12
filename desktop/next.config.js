/** @type {import('next').NextConfig} */
const nextConfig = {
  // Serve pages from renderer/pages
  pageExtensions: ["tsx", "ts", "jsx", "js"],
  // Use renderer directory as the source
  distDir: ".next",
  // Webpack config for OGL (ESM package)
  webpack: (config) => {
    return config;
  },
};

module.exports = nextConfig;
