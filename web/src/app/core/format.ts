/** Mises en forme françaises des données affichées. */

const NUMBER = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 });
const DATE = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });

/** 5384 → « 1 h 30 min » ; 1699 → « 28 min ». */
export function formatDuration(seconds: number | null | undefined): string | null {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return null;
  }
  const totalMinutes = Math.round(seconds / 60);
  if (totalMinutes < 1) {
    return 'moins d’une minute';
  }
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  if (hours === 0) {
    return `${minutes} min`;
  }
  return minutes === 0 ? `${hours} h` : `${hours} h ${String(minutes).padStart(2, '0')} min`;
}

/** 17.18 → « 17,2 g ». */
export function formatGrams(grams: number | null | undefined): string | null {
  if (grams === null || grams === undefined || !Number.isFinite(grams)) {
    return null;
  }
  return `${NUMBER.format(grams)} g`;
}

/** [90, 35, 18] → « 90 × 35 × 18 mm ». */
export function formatSize(size: readonly number[] | null | undefined): string | null {
  if (!size || size.length !== 3) {
    return null;
  }
  return `${size.map((value) => NUMBER.format(value)).join(' × ')} mm`;
}

/** 1536 → « 1,5 Ko ». */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} octets`;
  }
  const units = ['Ko', 'Mo', 'Go'];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${NUMBER.format(value)} ${units[unit]}`;
}

/** 29938.3 → « 29,9 cm³ ». */
export function formatVolume(mm3: number | null | undefined): string | null {
  if (mm3 === null || mm3 === undefined || !Number.isFinite(mm3) || mm3 <= 0) {
    return null;
  }
  return `${NUMBER.format(mm3 / 1000)} cm³`;
}

/** Date ISO → « 17 novembre 2026 ». */
export function formatDate(iso: string): string {
  return DATE.format(new Date(iso));
}

/** Accord simple : 1 pièce, 2 pièces. */
export function plural(count: number, singular: string, pluralForm = `${singular}s`): string {
  return `${new Intl.NumberFormat('fr-FR').format(count)} ${count > 1 ? pluralForm : singular}`;
}
