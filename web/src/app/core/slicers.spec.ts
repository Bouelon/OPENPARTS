import { SLICERS, slicerLink } from './slicers';

describe('liens vers les trancheurs', () => {
  const file = 'https://openparts.example/api/files/123/cale-v1.0.0.3mf';

  it('encode l’adresse du fichier dans le lien d’application', () => {
    expect(SLICERS.map((s) => slicerLink(s, file))).toEqual([
      'prusaslicer://open?file=https%3A%2F%2Fopenparts.example%2Fapi%2Ffiles%2F123%2Fcale-v1.0.0.3mf',
      'orcaslicer://open?file=https%3A%2F%2Fopenparts.example%2Fapi%2Ffiles%2F123%2Fcale-v1.0.0.3mf',
      'bambustudio://open?file=https%3A%2F%2Fopenparts.example%2Fapi%2Ffiles%2F123%2Fcale-v1.0.0.3mf',
    ]);
  });

  it('refuse les adresses relatives ou d’un autre schéma', () => {
    const [prusa] = SLICERS;
    expect(slicerLink(prusa!, '/api/files/123')).toBeNull();
    expect(slicerLink(prusa!, 'javascript:alert(1)')).toBeNull();
    expect(slicerLink(prusa!, 'file:///etc/passwd')).toBeNull();
  });
});
