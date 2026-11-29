/**
 * Mises en forme des données affichées, dans la langue du build : `$localize.locale`
 * (posé par Angular dans chaque build traduit, absent en développement et en test → français).
 */

/** Langues prises en charge par les mises en forme. */
export type FormatLocale = 'fr' | 'en';

/** Langue active du build ; français par défaut. */
export function activeLocale(): FormatLocale {
  const locale = typeof $localize === 'undefined' ? undefined : $localize.locale;
  return locale?.toLowerCase().startsWith('en') ? 'en' : 'fr';
}

/** Étiquette BCP 47 pour Intl et toLocaleString : 'fr-FR', ou 'en-GB' (unités métriques, jour-mois-année). */
export function localeTag(locale: FormatLocale = activeLocale()): string {
  return locale === 'en' ? 'en-GB' : 'fr-FR';
}

const numberFormats = new Map<string, Intl.NumberFormat>();
const dateFormats = new Map<string, Intl.DateTimeFormat>();

function decimal(): Intl.NumberFormat {
  const tag = localeTag();
  let format = numberFormats.get(tag);
  if (!format) {
    format = new Intl.NumberFormat(tag, { maximumFractionDigits: 1 });
    numberFormats.set(tag, format);
  }
  return format;
}

function longDate(): Intl.DateTimeFormat {
  const tag = localeTag();
  let format = dateFormats.get(tag);
  if (!format) {
    format = new Intl.DateTimeFormat(tag, { day: 'numeric', month: 'long', year: 'numeric' });
    dateFormats.set(tag, format);
  }
  return format;
}

/** 5384 → « 1 h 30 min » ; 1699 → « 28 min ». */
export function formatDuration(seconds: number | null | undefined): string | null {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return null;
  }
  const totalMinutes = Math.round(seconds / 60);
  if (totalMinutes < 1) {
    return $localize`:@@format.duration.lessThanMinute:moins d’une minute`;
  }
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  if (hours === 0) {
    return $localize`:@@format.duration.minutes:${minutes}:minutes: min`;
  }
  if (minutes === 0) {
    return $localize`:@@format.duration.hours:${hours}:hours: h`;
  }
  const padded = String(minutes).padStart(2, '0');
  return $localize`:@@format.duration.hoursMinutes:${hours}:hours: h ${padded}:minutes: min`;
}

/** 17.18 → « 17,2 g ». */
export function formatGrams(grams: number | null | undefined): string | null {
  if (grams === null || grams === undefined || !Number.isFinite(grams)) {
    return null;
  }
  return `${decimal().format(grams)} g`;
}

/** [90, 35, 18] → « 90 × 35 × 18 mm ». */
export function formatSize(size: readonly number[] | null | undefined): string | null {
  if (!size || size.length !== 3) {
    return null;
  }
  const format = decimal();
  return `${size.map((value) => format.format(value)).join(' × ')} mm`;
}

/** 1536 → « 1,5 Ko ». */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) {
    return $localize`:@@format.bytes:${bytes}:bytes: octets`;
  }
  const units = [
    $localize`:@@format.unit.kilobyte:Ko`,
    $localize`:@@format.unit.megabyte:Mo`,
    $localize`:@@format.unit.gigabyte:Go`,
  ];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${decimal().format(value)} ${units[unit]}`;
}

/** 29938.3 → « 29,9 cm³ ». */
export function formatVolume(mm3: number | null | undefined): string | null {
  if (mm3 === null || mm3 === undefined || !Number.isFinite(mm3) || mm3 <= 0) {
    return null;
  }
  return `${decimal().format(mm3 / 1000)} cm³`;
}

/** Date ISO → « 17 novembre 2026 » (« 17 November 2026 » en anglais). */
export function formatDate(iso: string): string {
  return longDate().format(new Date(iso));
}

/**
 * Accord simple : 1 pièce, 2 pièces. Les deux formes sont fournies (déjà traduites) par
 * l'appelant ; la règle suit la langue : singulier pour 0 et 1 en français, pour 1 seul en anglais.
 */
export function plural(count: number, singular: string, pluralForm = `${singular}s`): string {
  const many = activeLocale() === 'en' ? count !== 1 : count > 1;
  return `${new Intl.NumberFormat(localeTag()).format(count)} ${many ? pluralForm : singular}`;
}
