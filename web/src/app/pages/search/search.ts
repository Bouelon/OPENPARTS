import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  signal,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { map, startWith, switchMap } from 'rxjs';

import type { Material, SearchOut } from '../../api/generated';
import { Api, type Loaded, loaded } from '../../core/api';
import { plural } from '../../core/format';
import {
  EMPTY_SEARCH,
  SORT_LABELS,
  type SearchState,
  type SortOption,
  activeFilterCount,
  fromQueryParams,
  toApiQuery,
  toQueryParams,
  toggle,
} from '../../core/search-params';
import { Seo } from '../../core/seo';
import { Icon } from '../../shared/icon';
import { PieceCard } from '../../shared/piece-card';
import { SearchBox } from '../../shared/search-box';

interface FacetOption {
  readonly value: string;
  readonly count: number;
  readonly checked: boolean;
}

type ListKey = 'tags' | 'materials' | 'licenses';

@Component({
  selector: 'op-search',
  imports: [RouterLink, Icon, PieceCard, SearchBox],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './search.html',
  styleUrl: './search.scss',
})
export class SearchPage {
  private readonly api = inject(Api);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);

  protected readonly sortLabels = SORT_LABELS;
  protected readonly sortOptions = Object.keys(SORT_LABELS) as SortOption[];
  protected readonly filtersOpen = signal(false);

  private readonly state$ = this.route.queryParams.pipe(map(fromQueryParams));
  protected readonly state = toSignal(this.state$, { initialValue: EMPTY_SEARCH });
  protected readonly result = toSignal(
    this.state$.pipe(
      switchMap((state) =>
        loaded(this.api.search(toApiQuery(state))).pipe(
          startWith<Loaded<SearchOut>>({ state: 'loading' }),
        ),
      ),
    ),
    { initialValue: { state: 'loading' } as Loaded<SearchOut> },
  );

  protected readonly found = computed(() => {
    const result = this.result();
    return result.state === 'ready' ? result.value : null;
  });
  protected readonly failed = computed(() => this.result().state === 'error');
  protected readonly filterCount = computed(() => activeFilterCount(this.state()));
  protected readonly heading = computed(() => {
    const q = this.state().q;
    return q ? `Résultats pour « ${q} »` : 'Catalogue';
  });
  protected readonly count = computed(() => {
    const found = this.found();
    return found ? plural(found.total, 'pièce') : null;
  });

  protected readonly materials = computed(() => this.options('materials', 'materials'));
  protected readonly tags = computed(() => this.options('tags', 'tags'));
  protected readonly licenses = computed(() => this.options('licenses', 'licenses'));

  protected readonly pages = computed(() => {
    const found = this.found();
    const current = this.state().page;
    if (!found || found.pages <= 1) {
      return [];
    }
    const last = found.pages;
    const wanted = new Set([1, last, current - 1, current, current + 1]);
    return [...wanted].filter((p) => p >= 1 && p <= last).sort((a, b) => a - b);
  });

  constructor() {
    const seo = inject(Seo);
    effect(() => {
      const state = this.state();
      const filtered = Boolean(state.q) || activeFilterCount(state) > 0 || state.page > 1;
      seo.set({
        title: state.q ? `Recherche « ${state.q} »` : 'Catalogue',
        description:
          'Recherchez des pièces imprimables en 3D par nom, usage, matière ou licence. Chaque pièce est construite et vérifiée automatiquement.',
        path: '/recherche',
        noindex: filtered,
      });
    });
  }

  protected toggleValue(key: ListKey, value: string): void {
    this.apply(toggle(this.state(), key, value as never));
  }

  protected setFlag(key: 'free' | 'validated', checked: boolean): void {
    this.apply({ ...this.state(), [key]: checked, page: 1 });
  }

  protected setSort(value: string): void {
    this.apply({ ...this.state(), sort: value as SortOption, page: 1 });
  }

  protected isChecked(event: Event): boolean {
    return (event.target as HTMLInputElement).checked;
  }

  protected selectValue(event: Event): string {
    return (event.target as HTMLSelectElement).value;
  }

  protected clearFilters(): void {
    this.apply({ ...EMPTY_SEARCH, q: this.state().q, sort: this.state().sort });
  }

  protected pageParams(page: number): Record<string, unknown> {
    return toQueryParams({ ...this.state(), page });
  }

  protected withoutParams(key: ListKey, value: string): Record<string, unknown> {
    return toQueryParams(toggle(this.state(), key, value as never));
  }

  protected flagOffParams(key: 'free' | 'validated'): Record<string, unknown> {
    return toQueryParams({ ...this.state(), [key]: false, page: 1 });
  }

  private apply(next: SearchState): void {
    void this.router.navigate([], { relativeTo: this.route, queryParams: toQueryParams(next) });
  }

  /** Valeurs d'une facette : celles des résultats, plus celles déjà cochées. */
  private options(facet: string, key: ListKey): FacetOption[] {
    const counts = this.found()?.facets[facet] ?? {};
    const selected = this.state()[key] as readonly (string | Material)[];
    const values = new Set([...Object.keys(counts), ...selected]);
    return [...values]
      .map((value) => ({ value, count: counts[value] ?? 0, checked: selected.includes(value) }))
      .sort((a, b) => Number(b.checked) - Number(a.checked) || b.count - a.count || a.value.localeCompare(b.value));
  }
}
