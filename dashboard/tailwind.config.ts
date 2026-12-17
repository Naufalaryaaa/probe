import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      colors: {
        canvas: "#F6F7F9",
        surface: "#FFFFFF",
        track: "#ECEFF4",
        hairline: "#DCE1EA",
        ink: {
          primary: "#101828",
          secondary: "#475467",
          muted: "#667085",
        },
        cobalt: "#1D4ED8",
      },
    },
  },
  plugins: [],
};

export default config;
