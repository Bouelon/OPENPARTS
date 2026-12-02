import { describe, expect, it } from 'vitest';

import { recommendationLabels } from './recommendations';

describe('recommendationLabels', () => {
  it('présente les recommandations de l’auteur comme conseillées', () => {
    expect(recommendationLabels('author')).toEqual({
      materials: 'Matières conseillées',
      print: 'Réglages conseillés',
    });
  });

  it('signale que les suggestions du mainteneur ne sont pas testées par l’auteur', () => {
    const labels = recommendationLabels('maintainer');
    expect(labels.materials).toBe('Matières suggérées (non testées par l’auteur)');
    expect(labels.print).toBe('Réglages suggérés (non testés par l’auteur)');
  });
});
