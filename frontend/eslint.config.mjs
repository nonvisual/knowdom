import { fileURLToPath } from "node:url";
import tseslint from "typescript-eslint";

import knowdom from "./tools/frontend-rules.mjs";

const network = ["fetch", "XMLHttpRequest", "WebSocket", "EventSource"];
const httpMessage = "Send HTTP requests through the typed client in src/api.";
const effectsMessage = "Use an event handler, loader, or XState instead of useEffect in features.";
const storageMessage = "Read and write browser storage in the session owner, not a feature view.";
const missionMessage = "Send events to the mission runner. Define transitions in its XState machine.";
const networkGlobals = network.map((name) => ({ name, message: httpMessage }));
const effectsImport = { name: "react", importNames: ["useEffect"], message: effectsMessage };

function restrictedMembers(names, message) {
  const pattern = `/^(${names.join("|")})$/`;
  return {
    selector: [
      `MemberExpression[property.name=${pattern}]`, `MemberExpression[property.value=${pattern}]`,
      `ObjectPattern > Property[key.name=${pattern}]`, `ObjectPattern > Property[key.value=${pattern}]`,
    ].join(", "),
    message,
  };
}
const effectsSyntax = restrictedMembers(["useEffect"], effectsMessage);
const storageSyntax = {
  selector: "ObjectPattern > Property[key.name=/^(sessionStorage|localStorage)$/], ObjectPattern > Property[key.value=/^(sessionStorage|localStorage)$/]",
  message: storageMessage,
};

export default [
  {
    files: ["src/**/*.{ts,tsx,js,jsx,mjs,cjs}"],
    linterOptions: { noInlineConfig: true, reportUnusedDisableDirectives: "error" },
    languageOptions: { parser: tseslint.parser, globals: { window: "readonly", self: "readonly" } },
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
        globals: networkGlobals,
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
      complexity: ["error", 20],
      "max-depth": ["error", 3],
      "no-restricted-imports": ["error", { paths: [effectsImport] }],
      "no-restricted-syntax": ["error", effectsSyntax],
    },
  },
  {
    files: ["src/features/**/*.{tsx,jsx}"],
    rules: {
      "no-restricted-syntax": ["error", effectsSyntax, storageSyntax],
      "no-restricted-globals": ["error", {
        globals: [
          ...networkGlobals,
          ...["sessionStorage", "localStorage"].map((name) => ({ name, message: storageMessage })),
        ],
        checkGlobalObject: true,
      }],
    },
  },
  {
    files: ["src/features/mission/**/*.{tsx,jsx}"],
    rules: {
      "no-restricted-imports": ["error", {
        paths: [
          effectsImport,
          { name: "react", importNames: ["useReducer"], message: missionMessage },
          { name: "xstate", importNames: ["createMachine", "createActor", "setup"], message: missionMessage },
        ],
      }],
      "no-restricted-syntax": ["error", effectsSyntax, storageSyntax,
        restrictedMembers(["useReducer", "createMachine", "createActor"], missionMessage)],
    },
  },
];
