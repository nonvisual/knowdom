import { ESLint } from "eslint";
import { expect, test } from "vitest";

const eslint = new ESLint();
const view = "src/features/mission/Mission.tsx";

async function lint(code, filePath = view) {
  const [result] = await eslint.lintText(code, { filePath });
  return result.messages.map(({ ruleId, message }) => `${ruleId}: ${message}`);
}

test.each([
  ['import { start as begin } from "../../api/mission"', "Use a feature query"],
  ['export * from "@/api/mission"', "Use a feature query"],
  ['import("/src/api/mission")', "Use a feature query"],
  ['sessionStorage.getItem("state")', "session owner"],
  ['window.localStorage.clear()', "session owner"],
  ['const { sessionStorage: store } = window', "session owner"],
  ['window.fetch("/health")', "typed client"],
  ['import { useReducer as reduce } from "react"', "mission runner"],
  ['React["useReducer"](transition, initial)', "mission runner"],
  ['import { setup } from "xstate"', "mission runner"],
  ['actor.createMachine({})', "mission runner"],
  ['React.useEffect(load)', "event handler"],
  ['globalThis.fetch("/health")', "typed client"],
  ['function render() { if (a) if (b) if (c) if (d) return null; }', "max-depth:"],
  [`function run() { ${"if (a) return; ".repeat(20)} }`, "complexity:"],
])("rejects %s in mission views", async (code, message) => {
  expect(await lint(code)).toContainEqual(expect.stringContaining(message));
});

test("view boundaries also apply outside the mission runner", async () => {
  const messages = await lint(`
    import { signIn } from "../../api/onboarding";
    sessionStorage.clear();
  `, "src/features/onboarding/SignIn.tsx");
  expect(messages).toContainEqual(expect.stringContaining("Use a feature query"));
  expect(messages).toContainEqual(expect.stringContaining("session owner"));
});

test("views may consume types, send events and own transient UI state", async () => {
  expect(await lint(`
    import { type Mission } from "../../api/mission";
    import { useState } from "react";
    function View({ mission, send }: Props) {
      const [expanded, setExpanded] = useState(false);
      return <button onClick={() => send({ type: "NEXT" })}>{mission.title}</button>;
    }
  `)).toEqual([]);
});

test("non-view owners can load data, restore a session and define the machine", async () => {
  expect(await lint(`
    import { load } from "../../api/mission";
    export const restore = () => load(sessionStorage.getItem("current"));
  `, "src/features/mission/queries.ts")).toEqual([]);
  expect(await lint(`
    import { createMachine } from "xstate";
    export const machine = createMachine({});
  `, "src/features/mission/machine.ts")).toEqual([]);
});
