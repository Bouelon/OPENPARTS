import type { RecommendedBy } from '../api/generated';

/** Intitulés des matières et réglages selon qui les propose (l'auteur ou le mainteneur de la copie). */
export function recommendationLabels(by: RecommendedBy): { materials: string; print: string } {
  if (by === 'author') {
    return {
      materials: $localize`:@@piece.facts.materials:Matières conseillées`,
      print: $localize`:@@piece.facts.print-settings:Réglages conseillés`,
    };
  }
  return {
    materials: $localize`:@@piece.facts.materials-suggested:Matières suggérées (non testées par l’auteur)`,
    print: $localize`:@@piece.facts.print-settings-suggested:Réglages suggérés (non testés par l’auteur)`,
  };
}
