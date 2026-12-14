import i18n, { type TFunction } from "i18next";
import { initReactI18next } from "react-i18next";
import { enZA } from "./locales/en-ZA";
import { zuZA } from "./locales/zu-ZA";

export { useTranslation, Trans } from "react-i18next";
export type { Resources } from "./locales/en-ZA";

export const LOCALES = [
  { code: "en-ZA", label: "English" },
  { code: "zu-ZA", label: "isiZulu" },
] as const;
export type Locale = (typeof LOCALES)[number]["code"];

const STORAGE_KEY = "assess.locale";

function initialLocale(): Locale {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "en-ZA" || saved === "zu-ZA") return saved;
  } catch {
    /* storage may be blocked; fall through to the default */
  }
  return navigator.language?.toLowerCase().startsWith("zu") ? "zu-ZA" : "en-ZA";
}

export function setupI18n(): typeof i18n {
  if (i18n.isInitialized) return i18n;
  const lng = initialLocale();
  void i18n.use(initReactI18next).init({
    resources: { "en-ZA": { translation: enZA }, "zu-ZA": { translation: zuZA as Record<string, unknown> } },
    lng,
    fallbackLng: "en-ZA",
    interpolation: { escapeValue: false },
    returnNull: false,
  });
  document.documentElement.lang = lng;
  return i18n;
}

export async function changeLocale(locale: Locale): Promise<void> {
  await i18n.changeLanguage(locale);
  document.documentElement.lang = locale;
  try {
    localStorage.setItem(STORAGE_KEY, locale);
  } catch {
    /* non-essential */
  }
}

export function currentLocale(): Locale {
  return (i18n.language as Locale) || "en-ZA";
}

/** Status values from the API rendered in the reader's language, falling back to a humanised code. */
export function statusLabel(t: TFunction, status: string | null | undefined): string {
  if (!status) return "";
  return t(`status.${status}`, { defaultValue: status.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase()) });
}
