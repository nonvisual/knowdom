import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import ts from "typescript";

function catalog(root, locale) {
  const path = join(root, "shared", "i18n", `${locale}.json`);
  const entries = JSON.parse(readFileSync(path, "utf8"));
  if (!entries || typeof entries !== "object" || Array.isArray(entries)
    || Object.values(entries).some((message) => typeof message !== "string" || !message.trim())) {
    throw new Error(`${path}: use a JSON object with nonempty string messages.`);
  }
  return new Set(Object.keys(entries));
}

function localeErrors(root) {
  const de = catalog(root, "de");
  const en = catalog(root, "en");
  const errors = [];
  const used = new Set();
  for (const [locale, keys, other] of [["de", de, en], ["en", en, de]]) {
    for (const key of other) {
      if (!keys.has(key)) errors.push(`${locale}.json: add missing key '${key}'.`);
    }
  }
  for (const entry of readdirSync(root, { recursive: true, withFileTypes: true })) {
    if (!entry.isFile() || !/\.(?:tsx?|[cm]?js|jsx)$/.test(entry.name) || /\.(?:test|spec)\./.test(entry.name)) continue;
    const path = join(entry.parentPath, entry.name);
    const source = ts.createSourceFile(path, readFileSync(path, "utf8"), ts.ScriptTarget.Latest, true);
    const translators = new Set(["t"]);
    for (const statement of source.statements) {
      if (!ts.isImportDeclaration(statement)) continue;
      const bindings = statement.importClause?.namedBindings;
      if (bindings && ts.isNamedImports(bindings)) {
        for (const element of bindings.elements) {
          if (element.propertyName?.text === "t") translators.add(element.name.text);
        }
      }
    }
    function visit(node) {
      if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && translators.has(node.expression.text)) {
        const key = node.arguments[1];
        const line = source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1;
        if (!key || !ts.isStringLiteralLike(key)) {
          errors.push(`${path}:${line}: use a literal translation key in t(locale, key).`);
        } else {
          used.add(key.text);
          if (!de.has(key.text) || !en.has(key.text)) {
            errors.push(`${path}:${line}: add key '${key.text}' to both locale catalogs.`);
          }
        }
      }
      ts.forEachChild(node, visit);
    }
    visit(source);
  }
  for (const key of new Set([...de, ...en])) {
    if (!used.has(key)) errors.push(`locale catalogs: remove unused key '${key}' or use it in the UI.`);
  }
  return errors;
}

const errors = localeErrors("src");
if (errors.length) {
  for (const error of errors) console.error(error);
  process.exitCode = 1;
} else {
  console.log("Frontend locale keys passed.");
}
