import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Bảng màu chính thức ASU
        maroon: {
          DEFAULT: "#8C1D40",
          dark: "#601030",
          light: "#B03A5B",
        },
        gold: {
          DEFAULT: "#FFC627",
          dark: "#E6AC00",
        },
        cream: "#FAF7F2",
      },
      fontFamily: {
        display: ["var(--font-display)", "sans-serif"],
        body: ["var(--font-body)", "sans-serif"],
      },
      borderRadius: {
        chat: "1.25rem",
      },
    },
  },
  plugins: [],
};
export default config;
