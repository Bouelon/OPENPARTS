import {
  EMPTY_SEARCH,
  activeFilterCount,
  fromQueryParams,
  toApiQuery,
  toQueryParams,
  toggle,
} from './search-params';

describe('paramètres de recherche', () => {
  it('lit l’adresse du site en ignorant les valeurs invalides', () => {
    const state = fromQueryParams({
      q: '  crochet ',
      tag: ['maison', 'Maison!', 'maison'],
      matiere: ['PETG', 'bois'],
      licence: 'MIT',
      libre: '1',
      validee: '0',
      tri: 'prix',
      page: '-2',
    });
    expect(state).toEqual({
      q: 'crochet',
      tags: ['maison'],
      materials: ['PETG'],
      licenses: ['MIT'],
      free: true,
      validated: false,
      sort: 'relevance',
      page: 1,
    });
  });

  it('écrit l’adresse sans les valeurs par défaut', () => {
    expect(toQueryParams(EMPTY_SEARCH)).toEqual({});
    expect(
      toQueryParams({ ...EMPTY_SEARCH, q: 'cale', materials: ['PLA'], sort: 'recent', page: 2 }),
    ).toEqual({ q: 'cale', matiere: ['PLA'], tri: 'recent', page: '2' });
  });

  it('fait l’aller-retour adresse ↔ état', () => {
    const state = { ...EMPTY_SEARCH, tags: ['maison'], licenses: ['MIT'], validated: true };
    expect(fromQueryParams(toQueryParams(state))).toEqual(state);
  });

  it('traduit l’état en requête d’API', () => {
    expect(toApiQuery({ ...EMPTY_SEARCH, q: 'cale', materials: ['PETG'], free: true })).toEqual({
      q: 'cale',
      tag: [],
      material: ['PETG'],
      license: [],
      free: true,
      validated: false,
      sort: 'relevance',
      page: 1,
      per_page: 24,
    });
  });

  it('coche et décoche un filtre en revenant à la première page', () => {
    const start = { ...EMPTY_SEARCH, page: 3 };
    const checked = toggle(start, 'materials', 'PLA');
    expect(checked.materials).toEqual(['PLA']);
    expect(checked.page).toBe(1);
    expect(toggle(checked, 'materials', 'PLA').materials).toEqual([]);
    expect(activeFilterCount({ ...checked, free: true, tags: ['a', 'b'] })).toBe(4);
  });
});
