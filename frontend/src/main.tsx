import { createRoot } from "react-dom/client";

import { Bootstrap, bootstrapLocale } from "./features/bootstrap/Bootstrap";

const root = document.getElementById("root");
if (!root) {
  throw new Error("Missing React root");
}

const search = window.location.search;
document.documentElement.lang = bootstrapLocale(search);
createRoot(root).render(<Bootstrap search={search} />);
