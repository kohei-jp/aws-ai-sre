import coreWebVitals from "eslint-config-next/core-web-vitals";
import typescript from "eslint-config-next/typescript";

const config = [
  { ignores: [".next/", "out/", "next-env.d.ts", "src/lib/api-types.gen.ts"] },
  ...coreWebVitals,
  ...typescript,
  {
    // データの取得は src/lib/api.ts に集約する。
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["src/lib/api.ts", "**/*.test.{ts,tsx}"],
    rules: { "no-restricted-globals": ["error", "fetch"] },
  },
];

export default config;
