import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { catchError, forkJoin, map, of, startWith } from 'rxjs';

import type { PieceList, SearchOut } from '../../api/generated';
import { Api, type Loaded, loaded } from '../../core/api';
import { Seo } from '../../core/seo';
import { SITE_CONFIG } from '../../core/site-config';
import { Icon } from '../../shared/icon';
import { PieceCard } from '../../shared/piece-card';
import { SearchBox } from '../../shared/search-box';
import { localeTag } from '../../core/format';

interface HomeData {
  readonly latest: PieceList;
  readonly facets: SearchOut['facets'] | null;
}

const LATEST_COUNT = 12;
const QUICK_TAGS = 8;

@Component({
  selector: 'op-home',
  imports: [RouterLink, Icon, PieceCard, SearchBox],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './home.html',
  styleUrl: './home.scss',
})
export class HomePage {
  private readonly api = inject(Api);
  protected readonly config = inject(SITE_CONFIG);

  protected readonly data = toSignal(
    loaded(
      forkJoin({
        latest: this.api.listPieces({ sort: 'recent', per_page: LATEST_COUNT }),
        // Les facettes sont un plus : leur absence ne bloque pas la page.
        facets: this.api.search({ per_page: 1 }).pipe(
          map((result) => result.facets),
          catchError(() => of(null)),
        ),
      }),
    ).pipe(startWith<Loaded<HomeData>>({ state: 'loading' })),
    { requireSync: true },
  );

  protected readonly materials = computed(() => entries(this.facets()?.['materials']));
  protected readonly tags = computed(() => entries(this.facets()?.['tags']).slice(0, QUICK_TAGS));
  protected readonly total = computed(() => {
    const data = this.data();
    return data.state === 'ready' ? { n: data.value.latest.total, label: new Intl.NumberFormat(localeTag()).format(data.value.latest.total) } : null;
  });

  protected readonly latest = computed(() => {
    const data = this.data();
    return data.state === 'ready' ? data.value.latest : null;
  });

  private readonly facets = computed(() => {
    const data = this.data();
    return data.state === 'ready' ? data.value.facets : null;
  });

  constructor() {
    inject(Seo).set({
      title: $localize`:@@home.seo.title:OpenParts`,
      description:
        $localize`:@@home.seo.description:Catalogue open source de pièces imprimables en 3D, construites et vérifiées automatiquement à partir de leur code OpenSCAD.`,
      path: '/',
    });
  }
}

function entries(counts: Record<string, number> | undefined): [string, number][] {
  return Object.entries(counts ?? {}).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}
