/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#f7f4ee",
        parchment: "#efeae1",
        ink: "#1c1917",
        graphite: "#57534e",
        accent: "#1d4ed8",
        accentSoft: "#dbe4ff",
      },
      fontFamily: {
        display: ['"Iowan Old Style"', "Palatino", "Georgia", "serif"],
        sans: ['"Inter"', "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
      },
      boxShadow: {
        paper: "0 1px 2px rgba(28,25,23,0.06), 0 12px 40px -18px rgba(28,25,23,0.25)",
        lift: "0 20px 60px -24px rgba(28,25,23,0.35)",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(10px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "pulse-soft": {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.55" },
        },
      },
      animation: {
        "fade-up": "fade-up 500ms cubic-bezier(0.22,1,0.36,1) both",
        "pulse-soft": "pulse-soft 1.6s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
