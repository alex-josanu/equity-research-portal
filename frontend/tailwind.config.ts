import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        paper: "#FAFAFA",
        surface: "#FFFFFF",
        hairline: "#E2E8F0",
        ink: "#0F172A",
        muted: "#64748B",
        buy: {
          bg: "#ECFDF5",
          text: "#065F46",
          border: "#A7F3D0",
        },
        hold: {
          bg: "#FFFBEB",
          text: "#92400E",
          border: "#FDE68A",
        },
        sell: {
          bg: "#FEF2F2",
          text: "#991B1B",
          border: "#FECACA",
        },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        mono: ["var(--font-jetbrains-mono)", "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
