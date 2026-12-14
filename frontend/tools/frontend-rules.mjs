import { dirname, isAbsolute, relative, resolve, sep } from "node:path";

const httpPackages = /^(axios|ky|ofetch|got|undici|cross-fetch|node-fetch|superagent|node:https?)(\/|$)/;
const labels = new Set(["aria-label", "alt", "label", "placeholder", "title"]);

function layer(path) {
  const [folder, feature] = path.split(sep);
  if (folder === "features" && feature) return `feature:${feature}`;
  if (folder === "shared" || folder === "api") return folder;
  return "app";
}

function permits(from, to) {
  if (from === to) return true;
  if (from === "app") return to.startsWith("feature:");
  if (from.startsWith("feature:")) return to === "api" || to === "shared";
  return from === "api" && to === "shared";
}

function reportedText(expression) {
  if (expression?.type === "Literal") {
    return typeof expression.value === "string" && expression.value.trim() !== "";
  }
  if (expression?.type === "TemplateLiteral") {
    return expression.quasis.some((part) => part.value.raw.trim() !== "");
  }
  if (expression?.type === "ConditionalExpression") {
    return reportedText(expression.consequent) || reportedText(expression.alternate);
  }
  if (expression?.type === "LogicalExpression") return reportedText(expression.right);
  if (expression?.type === "BinaryExpression" && expression.operator === "+") {
    return reportedText(expression.left) || reportedText(expression.right);
  }
  return false;
}

const imports = {
  meta: {
    schema: [{ type: "string" }],
    messages: {
      boundary: "{{from}} may not import {{to}}. Use the owning feature's entry point, API or shared layer as allowed.",
      dynamic: "Use a literal module path so the frontend import boundary can be checked.",
      http: "Send HTTP requests through the typed client in src/api.",
      view: "Use a feature query or action in the view. Keep runtime API imports in the data layer.",
    },
  },
  create(context) {
    const root = context.options[0];
    const file = context.physicalFilename;
    const from = layer(relative(root, file));
    const view = from.startsWith("feature:") && /\.[jt]sx$/.test(file);

    function checkImport(source) {
      if (!source) return;
      if (typeof source.value !== "string") {
        context.report({ node: source, messageId: "dynamic" });
        return;
      }
      const { value } = source;
      if (from !== "api" && httpPackages.test(value)) {
        context.report({ node: source, messageId: "http" });
      }
      let destination;
      if (value.startsWith("@/") || value.startsWith("/src/")) {
        destination = resolve(root, value.replace(/^(?:@|\/src)\//, ""));
      } else if (value.startsWith(".") || isAbsolute(value)) {
        destination = resolve(dirname(file), value);
      } else {
        return;
      }
      const local = relative(root, destination);
      const to = local.startsWith(`..${sep}`) || local === ".." ? "outside src" : layer(local);
      if (view && to === "api" && !typeOnly(source.parent)) {
        context.report({ node: source, messageId: "view" });
      }
      if (!permits(from, to)) {
        context.report({ node: source, messageId: "boundary", data: { from, to } });
      }
    }

    return {
      ImportDeclaration: (node) => checkImport(node.source),
      ExportNamedDeclaration: (node) => checkImport(node.source),
      ExportAllDeclaration: (node) => checkImport(node.source),
      ImportExpression: (node) => checkImport(node.source),
      "CallExpression[callee.name='require']": (node) => checkImport(node.arguments[0]),
      TSImportType: (node) => checkImport(node.source),
    };
  },
};

function typeOnly(node) {
  if (node.type === "TSImportType" || node.importKind === "type" || node.exportKind === "type") {
    return true;
  }
  return node.specifiers?.length > 0 && node.specifiers.every(
    (specifier) => specifier.importKind === "type" || specifier.exportKind === "type",
  );
}

const strings = {
  meta: {
    schema: [],
    messages: { i18n: "Use a translation key from the de and en catalogs for visible text." },
  },
  create(context) {
    const report = (node) => context.report({ node, messageId: "i18n" });
    return {
      JSXText(node) {
        if (node.value.trim()) report(node);
      },
      JSXExpressionContainer(node) {
        if (node.parent.type !== "JSXAttribute" && reportedText(node.expression)) report(node);
      },
      JSXAttribute(node) {
        if (!labels.has(node.name.name)) return;
        const expression = node.value?.type === "JSXExpressionContainer"
          ? node.value.expression
          : node.value;
        if (reportedText(expression)) report(node);
      },
    };
  },
};

const issueRef = {
  meta: {
    schema: [],
    messages: { reference: "Add an issue reference such as TODO #123 or remove the TODO." },
  },
  create(context) {
    return {
      Program() {
        for (const comment of context.sourceCode.getAllComments()) {
          for (const line of comment.value.split("\n")) {
            if (/\bTODO\b/i.test(line) && !/#\d+\b/.test(line)) {
              context.report({ loc: comment.loc, messageId: "reference" });
              break;
            }
          }
        }
      },
    };
  },
};

export default { rules: { imports, strings, "issue-ref": issueRef } };
