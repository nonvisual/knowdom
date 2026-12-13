import { fileURLToPath } from "node:url";
import tseslint from "typescript-eslint";

import knowdom from "./tools/frontend-rules.mjs";

const network = ["fetch", "XMLHttpRequest", "WebSocket", "EventSource"];
const httpMessage = "Send HTTP requests through the typed client in src/api.";
const effectsMessage = "Use an event handler, loader, or XState instead of useEffect in features.";

export default [
  {
    files: ["src/**/*.{ts,tsx,js,jsx,mjs,cjs}"],
    linterOptions: { noInlineConfig: true, reportUnusedDisableDirectives: "error" },
    languageOptions: { parser: tseslint.parser },
    plugins: { "@typescript-eslint": tseslint.plugin, knowdom },
    rules: {
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/ban-ts-comment": ["error", {
        "ts-ignore": true, "ts-nocheck": true, "ts-expect-error": true,
      }],
      "knowdom/imports": ["error", fileURLToPath(new URL("./src", import.meta.url))],
      "knowdom/strings": "error",
      "knowdom/issue-ref": "error",
    },
  },
  {
    files: ["src/**/*.{ts,tsx,js,jsx,mjs,cjs}"],
    ignores: ["src/api/**"],
    rules: {
      "no-restricted-globals": ["error", {
        globals: network.map((name) => ({ name, message: httpMessage })),
        checkGlobalObject: true,
      }],
      "no-restricted-properties": ["error", {
        object: "navigator", property: "sendBeacon", message: httpMessage,
      }],
    },
  },
  {
    files: ["src/features/**/*.{ts,tsx,js,jsx,mjs,cjs}"],
    rules: {
      "no-restricted-imports": ["error", {
        paths: [{ name: "react", importNames: ["useEffect"], message: effectsMessage }],
      }],
      "no-restricted-syntax": ["error", {
        selector: "MemberExpression[property.name='useEffect'], MemberExpression[property.value='useEffect'], ObjectPattern > Property[key.name='useEffect']",
        message: effectsMessage,
      }],
    },
  },
];
