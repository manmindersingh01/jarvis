import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./renderer/pages/**/*.{js,ts,jsx,tsx}",
    "./renderer/components/**/*.{js,ts,jsx,tsx}",
    "./pages/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        jaris: {
          bg: "#0a0a0f",
          dark: "#0d0d14",
          panel: "#111119",
          border: "#1a1a2e",
          blue: "#4fc3f7",
          purple: "#9C43FE",
          cyan: "#4CC2E9",
          dim: "#667788",
        },
      },
      animation: {
        "pulse-slow": "pulse 3s ease-in-out infinite",
        "pulse-dot": "pulse-dot 1.5s ease-in-out infinite",
      },
      keyframes: {
        "pulse-dot": {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.3" },
        },
      },
    },
  },
  plugins: [],
};

export default config;
