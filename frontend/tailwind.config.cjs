const { dark } = require("daisyui/src/theming/themes");

module.exports = {
  content: ["./index.html", "./src/**/*.{vue,ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: "#38bdf8",
      },
      fontFamily: {
        display: ["Space Grotesk", "Inter", "ui-sans-serif", "system-ui"],
      },
    },
  },
  plugins: [require("daisyui")],
  daisyui: {
    darkTheme: "webagent",
    themes: [
      {
        webagent: {
          ...dark,
          primary: "#38bdf8",
          "primary-content": "#010b14",
          secondary: "#9333ea",
          accent: "#0ea5e9",
          neutral: "#1f2937",
          "base-100": "#020617",
          "base-200": "#0f172a",
          "base-300": "#1e293b",
        },
      },
    ],
  },
};
