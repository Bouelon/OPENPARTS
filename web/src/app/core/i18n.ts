/**
 * Langues du site. Chaque langue est un build séparé (i18n intégré d'Angular) :
 * le français, langue source, est servi à la racine ; l'anglais sous « /en/ ».
 * Les chemins des pages sont les mêmes dans toutes les langues.
 */

export interface Language {
  /** Code BCP 47 du build (LOCALE_ID). */
  readonly code: string;
  /** Préfixe des adresses (« » pour la racine). */
  readonly prefix: string;
  /** Nom de la langue, écrit dans cette langue (pour le sélecteur). */
  readonly label: string;
  /** Valeur de og:locale. */
  readonly ogLocale: string;
}

/** Langue source, servie à la racine (aussi le x-default des liens hreflang). */
export const DEFAULT_LANGUAGE: Language = { code: 'fr', prefix: '', label: 'Français', ogLocale: 'fr_FR' };

export const LANGUAGES: readonly Language[] = [
  DEFAULT_LANGUAGE,
  { code: 'en', prefix: '/en', label: 'English', ogLocale: 'en_GB' },
];

/** Langue d'un code (« en-GB » → anglais) ; la langue source si le code est inconnu. */
export function languageOf(code: string | null | undefined): Language {
  const base = (code ?? '').toLowerCase().split('-')[0];
  return LANGUAGES.find((language) => language.code === base) ?? DEFAULT_LANGUAGE;
}

/**
 * Adresse d'un chemin du site dans une langue : « /p/x » → « /en/p/x ».
 * Le chemin donné est celui du routeur (sans préfixe de langue).
 */
export function localizedPath(path: string, language: Language): string {
  const clean = path.startsWith('/') ? path : `/${path}`;
  if (!language.prefix) {
    return clean;
  }
  return clean === '/' ? `${language.prefix}/` : `${language.prefix}${clean}`;
}

/**
 * Retire le préfixe d'une langue d'une adresse complète du site
 * (« /en/recherche?q=x » → « /recherche?q=x ») ; inchangée sinon.
 */
export function stripLanguagePrefix(path: string): string {
  for (const language of LANGUAGES) {
    if (!language.prefix) {
      continue;
    }
    if (path === language.prefix) {
      return '/';
    }
    if (path.startsWith(`${language.prefix}/`) || path.startsWith(`${language.prefix}?`)) {
      const rest = path.slice(language.prefix.length);
      return rest.startsWith('/') ? rest : `/${rest}`;
    }
  }
  return path;
}

/** Texte d'une pièce dans une langue (traduction du manifeste). */
export interface TranslatedText {
  readonly name?: string | null;
  readonly description?: string | null;
}

/** Pièce ou version avec son nom, sa description et leurs traductions (champ `translations`). */
export interface Translatable extends TranslatedText {
  readonly translations?: Readonly<Record<string, TranslatedText>>;
}

/** Nom de la pièce dans la langue donnée, sinon le nom d'origine. */
export function translatedName(item: Translatable, language: Language): string | null {
  return item.translations?.[language.code]?.name ?? item.name ?? null;
}

/** Description de la pièce dans la langue donnée, sinon la description d'origine. */
export function translatedDescription(item: Translatable, language: Language): string | null {
  return item.translations?.[language.code]?.description ?? item.description ?? null;
}
