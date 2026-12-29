import { localeFromSearch, t } from "../../shared/i18n/messages";

export { localeFromSearch as bootstrapLocale };

export function TabletLoading({ search }: { search: string }) {
  return <main className="kd-theme kid-auth"><p role="status">{t(localeFromSearch(search), "runner.loading")}</p></main>;
}

export function Bootstrap({ search }: { search: string }) {
  const locale = localeFromSearch(search);
  return <main><h1>{t(locale, "bootstrap.heading")}</h1></main>;
}
