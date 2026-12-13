import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import { formatMathNumber } from "../../shared/mathNotation";
import { Bootstrap, bootstrapLocale } from "./Bootstrap";

it.each([
  ["", "de", "Lernen mit Knowdom"],
  ["?lang=en", "en", "Learn with Knowdom"],
  ["?lang=fr", "de", "Lernen mit Knowdom"],
])("renders the F-029 bootstrap heading for %s", (search, locale, heading) => {
  expect(bootstrapLocale(search)).toBe(locale);
  expect(renderToStaticMarkup(<Bootstrap search={search} />)).toContain(`<h1>${heading}</h1>`);
  expect(formatMathNumber(1234.5)).toBe("1.234,5");
});
