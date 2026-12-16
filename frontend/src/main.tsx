import { Suspense } from "react";
import { createRoot } from "react-dom/client";

import { Bootstrap, bootstrapLocale } from "./features/bootstrap/Bootstrap";

const root = document.getElementById("root");
if (!root) {
  throw new Error("Missing React root");
}

const search = window.location.search;
const locale = bootstrapLocale(search);
document.documentElement.lang = locale;
const app = createRoot(root);
if (import.meta.env.MODE === "home-trial-kid"
    || (import.meta.env.DEV && import.meta.env.VITE_KNOWDOM_SYNTHETIC_ONBOARDING === "1"
      && location.pathname === "/kid")) {
  void Promise.all([
    import("./features/kidAuth/KidAuth"),
    import("./features/mission/NumericRunner"),
  ]).then(([{ KidAuth, restoreKidSession }, { NumericRunner }]) => {
    const initial = restoreKidSession();
    app.render(<Suspense><KidAuth locale={locale} initial={initial} Runner={NumericRunner} /></Suspense>);
  });
} else if (import.meta.env.MODE === "home-trial-parent"
    || (import.meta.env.DEV && import.meta.env.VITE_KNOWDOM_SYNTHETIC_ONBOARDING === "1")) {
  void import("./features/onboarding/Onboarding").then(({ Onboarding, restoreOnboarding }) => {
    const initial = restoreOnboarding();
    app.render(<Suspense><Onboarding locale={locale} initial={initial} /></Suspense>);
  });
} else {
  app.render(<Bootstrap search={search} />);
}
