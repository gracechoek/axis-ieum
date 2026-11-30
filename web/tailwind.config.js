/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["Pretendard Variable", "Pretendard", "Apple SD Gothic Neo", "system-ui", "sans-serif"] },
      fontSize: { "2xs": ["11px", "16px"], xs: ["12px", "17px"], sm: ["13px", "19px"], base: ["14px", "21px"] },
      colors: {
        canvas: "#F6F6F3",
        ink: { DEFAULT: "#17181A", 2: "#4F5357", 3: "#83878C", 4: "#B4B7BB" },
        line: { DEFAULT: "#E7E6E1", strong: "#D9D8D2" },
        brand: { DEFAULT: "#1D5F3A", 600: "#174D2F", 50: "#EEF4F0", 100: "#DCE9E0" },
        night: { DEFAULT: "#0E1612", 2: "#16211B", 3: "#22302A" },
        good: { DEFAULT: "#2F7A4F", bg: "#ECF5EF" },
        warn: { DEFAULT: "#9A5B0B", bg: "#FBF3E4" },
        bad: { DEFAULT: "#B42318", bg: "#FCEEEC" },
        info: { DEFAULT: "#2457A6", bg: "#EDF2FB" },
        before: "#C0843A",
        after: "#0F7A4A",
      },
      boxShadow: {
        card: "0 1px 2px rgba(16,24,20,0.04), 0 0 0 1px rgba(16,24,20,0.02)",
        pop: "0 8px 24px -6px rgba(16,24,20,0.16), 0 2px 6px rgba(16,24,20,0.06)",
      },
      borderRadius: { xl: "12px" },
    },
  },
  plugins: [],
};
