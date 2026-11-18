import { describe, expect, it } from 'vitest';

import type { Parameter } from '../api/generated';
import { defaultValues, parseValue, sliderStep, valueProblem } from './variants';

const largeur: Parameter = { name: 'largeur', type: 'number', default: 40, min: 10, max: 200 };
const cases: Parameter = { name: 'cases', type: 'integer', default: 2, min: 1, max: 8 };
const forme: Parameter = { name: 'forme', type: 'enum', default: 'carre', choices: ['carre', 'rond'] };
const pas: Parameter = { name: 'pas', type: 'enum', default: 2, choices: [1, 2, 5] };

describe('personnalisateur : valeurs', () => {
  it('reprend les valeurs par défaut', () => {
    expect(defaultValues([largeur, cases])).toEqual({ largeur: 40, cases: 2 });
  });

  it('choisit un pas de curseur lisible', () => {
    expect(sliderStep(largeur)).toBe(2);
    expect(sliderStep(cases)).toBe(1);
    expect(sliderStep({ ...largeur, min: 0, max: 1 })).toBe(0.01);
    expect(sliderStep({ name: 'x', type: 'number', default: 1 })).toBe(0.1);
  });

  it('lit les saisies selon le type', () => {
    expect(parseValue(largeur, '12,5')).toBe(12.5);
    expect(parseValue(largeur, 'abc')).toBeNull();
    expect(parseValue(largeur, '')).toBeNull();
    expect(parseValue(cases, '3.6')).toBe(4);
    expect(parseValue(forme, 'rond')).toBe('rond');
    expect(parseValue(pas, '5')).toBe(5);
    expect(parseValue(pas, '3')).toBeNull();
  });

  it('signale les valeurs hors limites', () => {
    expect(valueProblem(largeur, 5)).toBe('au moins 10');
    expect(valueProblem(largeur, 250)).toBe('au plus 200');
    expect(valueProblem(largeur, 50)).toBeNull();
    expect(valueProblem(largeur, null)).toBe('valeur illisible');
  });
});
