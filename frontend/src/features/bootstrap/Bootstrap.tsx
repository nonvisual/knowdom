import { localeFromSearch, t } from "../../shared/i18n/messages";

export { localeFromSearch as bootstrapLocale };

export function Bootstrap({ search }: { search: string }) {
  const locale = localeFromSearch(search);
  return <main><h1>{t(locale, "bootstrap.heading")}</h1></main>;
}
