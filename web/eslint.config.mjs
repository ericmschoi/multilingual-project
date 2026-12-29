import next from "eslint-config-next/core-web-vitals";
import typescript from "eslint-config-next/typescript";

const config = [
  { ignores: [".next/**", "next-env.d.ts", "src/api/schema.d.ts", "playwright-report/**", "test-results/**"] },
  ...next,
  ...typescript,
];

export default config;
