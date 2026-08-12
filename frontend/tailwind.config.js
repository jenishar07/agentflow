/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        dark: {
          bg: "#0B0F19",
          card: "#161B26",
          border: "#232D3F",
          accent: "#3B82F6",
        }
      }
    },
  },
  plugins: [],
}
