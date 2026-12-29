import { Suspense, type ComponentProps } from "react";
import { createRoot } from "react-dom/client";

import { Bootstrap, bootstrapLocale, TabletLoading } from "./features/bootstrap/Bootstrap";

const root = document.getElementById("root");
if (!root) {
  throw new Error("Missing React root");
}

const search = window.location.search;
const locale = bootstrapLocale(search);
document.documentElement.lang = locale;
const app = createRoot(root);
if (import.meta.env.DEV && import.meta.env.VITE_KNOWDOM_SYNTHETIC_ONBOARDING === "1") {
  if (location.pathname === "/kid") {
    void Promise.all([
      import("./features/kidAuth/KidAuth"),
      import("./features/mission/NumericRunner"),
      import("./features/kingdom/KingdomTown"),
      import("./features/kingdom/PetArt"),
      import("./features/kingdom/Buildings"),
    ]).then(([{ KidAuth, restoreKidSession }, { NumericRunner }, { KingdomTown }, { PetArt }, { SiteArt }]) => {
      const initial = restoreKidSession();
      const artwork = { PetArt, SiteArt };
      const Runner: ComponentProps<typeof KidAuth>["Runner"] = (props) => <NumericRunner {...props} artwork={artwork} />;
      app.render(<Suspense fallback={<TabletLoading search={search} />}>
        <KidAuth locale={locale} initial={initial} Runner={Runner} Town={KingdomTown} />
      </Suspense>);
    });
  } else {
    void import("./features/onboarding/Onboarding").then(({ Onboarding, restoreOnboarding }) => {
      const initial = restoreOnboarding();
      app.render(<Suspense><Onboarding locale={locale} initial={initial} /></Suspense>);
    });
  }
} else {
  app.render(<Bootstrap search={search} />);
}
