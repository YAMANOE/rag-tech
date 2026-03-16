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
        // Primary: Red-Shemagh — deep Jordanian red inspired by the keffiyeh
        brand: {
          50:  "#FFF0F0",
          100: "#FFD6D6",
          200: "#FFB0B0",
          300: "#FF8585",
          400: "#E04545",
          500: "#C40000",
          600: "#A80000",
          700: "#8B0000",
          800: "#6D0000",
          900: "#4A0000",
          950: "#2D0000",
        },
        // Secondary: Petra Sand — earthy ochre from the rose-red city
        petra: {
          50:  "#FDF8F0",
          100: "#F5E6CC",
          200: "#E8C99A",
          300: "#D2B48C",
          400: "#C49A6A",
          500: "#B08050",
          600: "#8B6030",
          700: "#6B4015",
          800: "#4D2D0E",
          900: "#2E1A08",
        },
        // Parchment: Off-white, old manuscript feel
        parchment: {
          DEFAULT: "#F5F5DC",
          50:  "#FEFEF7",
          100: "#F5F5DC",
          200: "#EDECC4",
          300: "#E0DFA8",
        },
        surface: {
          DEFAULT: "#ffffff",
          muted:   "#faf9f6",   // warm parchment tint
          subtle:  "#F5EFE6",
        },
        border: {
          DEFAULT: "#E5D8C8",   // warm petra-tinted border
          strong:  "#D2B48C",
        },
      },
      fontFamily: {
        // Tajawal — clean, modern, official Arabic feel
        sans: ["Tajawal", "ui-sans-serif", "system-ui", "sans-serif"],
        // El Messiri — calligraphic warmth for headings and brand text
        arabic: ["El Messiri", "Tajawal", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      boxShadow: {
        card: "0 1px 4px 0 rgba(0,0,0,0.06), 0 4px 24px 0 rgba(139,0,0,0.06)",
        shemagh: "0 4px 32px 0 rgba(139,0,0,0.18)",
      },
    },
  },
  plugins: [],
};

export default config;
