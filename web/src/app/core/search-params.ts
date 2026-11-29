import type { Params } from '@angular/router';

import type { Material } from '../api/generated';
import type { Query } from './api';

/** Matières reconnues (vocabulaire contrôlé du manifeste). */
export const MATERIALS: readonly Material[] = [
  'PLA',
  'PLA-CF',
  'PETG',
  'PETG-CF',
  'ABS',
  'ASA',
  'TPU',
  'PA',
  'PA-CF',
  'PC',
  'HIPS',
  'PVA',
  'RESIN',
];

export type SortOption = 'relevance' | 'recent' | 'name';

export const SORT_LABELS: Readonly<Record<SortOption, string>> = {
  relevance: $localize`:@@search.sort.relevance:Pertinence`,
  recent: $localize`:@@search.sort.recent:Plus récentes`,
  name: $localize`:@@search.sort.name:Nom`,
};

export const PER_PAGE = 24;

/** État d'une recherche, tel que lu dans l'adresse du site. */
export interface SearchState {
  readonly q: string;
  readonly tags: readonly string[];
  readonly materials: readonly Material[];
  readonly licenses: readonly string[];
  readonly free: boolean;
  readonly validated: boolean;
  readonly sort: SortOption;
  readonly page: number;
}

export const EMPTY_SEARCH: SearchState = {
  q: '',
  tags: [],
  materials: [],
  licenses: [],
  free: false,
  validated: false,
  sort: 'relevance',
  page: 1,
};

const TAG = /^[a-z0-9][a-z0-9-]{0,31}$/;
const LICENSE = /^[A-Za-z0-9.+-]{1,64}$/;

function list(value: unknown): string[] {
  if (Array.isArray(value)) {
    return value.filter((item): item is string => typeof item === 'string');
  }
  return typeof value === 'string' ? [value] : [];
}

function unique<T>(values: readonly T[]): T[] {
  return [...new Set(values)];
}

/**
 * Lit les paramètres de l'adresse (/recherche?q=…&matiere=PLA&tag=maison…).
 * Les valeurs invalides sont ignorées plutôt que de provoquer une erreur.
 */
export function fromQueryParams(params: Params): SearchState {
  const q = typeof params['q'] === 'string' ? params['q'].trim().slice(0, 200) : '';
  const sort = params['tri'];
  const page = Number(params['page']);
  return {
    q,
    tags: unique(list(params['tag']).filter((t) => TAG.test(t))),
    materials: unique(
      list(params['matiere']).filter((m): m is Material => MATERIALS.includes(m as Material)),
    ),
    licenses: unique(list(params['licence']).filter((l) => LICENSE.test(l))),
    free: params['libre'] === '1',
    validated: params['validee'] === '1',
    sort: sort === 'recent' || sort === 'name' ? sort : 'relevance',
    page: Number.isInteger(page) && page >= 1 && page <= 500 ? page : 1,
  };
}

/** Paramètres de l'adresse pour un état (valeurs par défaut omises). */
export function toQueryParams(state: SearchState): Params {
  const params: Params = {};
  if (state.q) params['q'] = state.q;
  if (state.tags.length) params['tag'] = [...state.tags];
  if (state.materials.length) params['matiere'] = [...state.materials];
  if (state.licenses.length) params['licence'] = [...state.licenses];
  if (state.free) params['libre'] = '1';
  if (state.validated) params['validee'] = '1';
  if (state.sort !== 'relevance') params['tri'] = state.sort;
  if (state.page > 1) params['page'] = String(state.page);
  return params;
}

/** Requête de l'API /search correspondant à l'état. */
export function toApiQuery(state: SearchState): Query {
  return {
    q: state.q,
    tag: state.tags,
    material: state.materials,
    license: state.licenses,
    free: state.free,
    validated: state.validated,
    sort: state.sort,
    page: state.page,
    per_page: PER_PAGE,
  };
}

/** Nombre de filtres actifs (hors texte et tri). */
export function activeFilterCount(state: SearchState): number {
  return (
    state.tags.length +
    state.materials.length +
    state.licenses.length +
    (state.free ? 1 : 0) +
    (state.validated ? 1 : 0)
  );
}

/** Ajoute ou retire une valeur d'une liste, et revient à la première page. */
export function toggle<K extends 'tags' | 'materials' | 'licenses'>(
  state: SearchState,
  key: K,
  value: SearchState[K][number],
): SearchState {
  const current = state[key] as readonly string[];
  const next = current.includes(value)
    ? current.filter((item) => item !== value)
    : [...current, value];
  return { ...state, [key]: next, page: 1 };
}
