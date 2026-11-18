/**
 * Liens « Ouvrir dans le trancheur ».
 *
 * Les trancheurs installés enregistrent un schéma d'adresse et téléchargent le
 * fichier donné en paramètre. Le 3MF est préféré : il garde les unités.
 * PrusaSlicer n'accepte que les sites qu'il a approuvés ; les autres affichent
 * un avertissement ou refusent : le téléchargement direct reste proposé.
 */
export interface Slicer {
  readonly id: 'prusaslicer' | 'orcaslicer' | 'bambustudio';
  readonly name: string;
  readonly scheme: string;
}

export const SLICERS: readonly Slicer[] = [
  { id: 'prusaslicer', name: 'PrusaSlicer', scheme: 'prusaslicer' },
  { id: 'orcaslicer', name: 'OrcaSlicer', scheme: 'orcaslicer' },
  { id: 'bambustudio', name: 'Bambu Studio', scheme: 'bambustudio' },
];

/** Lien d'ouverture d'un fichier dans un trancheur (le fichier doit être en http(s)). */
export function slicerLink(slicer: Slicer, fileUrl: string): string | null {
  let url: URL;
  try {
    url = new URL(fileUrl);
  } catch {
    return null;
  }
  if (url.protocol !== 'https:' && url.protocol !== 'http:') {
    return null;
  }
  return `${slicer.scheme}://open?file=${encodeURIComponent(url.href)}`;
}
