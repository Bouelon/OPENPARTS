import {
  ChangeDetectionStrategy,
  Component,
  RESPONSE_INIT,
  computed,
  effect,
  inject,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { catchError, combineLatest, map, of, startWith, switchMap, throwError } from 'rxjs';

import type {
  FileOut,
  Parameter,
  PieceDetail,
  Supports,
  VersionDetail,
} from '../../api/generated';
import { Api, ApiError, type Loaded, loaded } from '../../core/api';
import {
  formatBytes,
  formatDate,
  formatDuration,
  formatGrams,
  formatSize,
  formatVolume,
} from '../../core/format';
import { Seo } from '../../core/seo';
import { upstreamBadge } from '../../core/upstream';
import { Icon } from '../../shared/icon';
import { ValidationBadge } from '../../shared/validation-badge';
import { Customizer } from './customizer';
import { ManagePanel } from './manage-panel';
import { SlicerMenu } from './slicer-menu';
import { Viewer } from './viewer';

interface PieceView {
  readonly piece: PieceDetail;
  /** Version affichée (la dernière par défaut, ou celle du paramètre « v »). */
  readonly version: VersionDetail | null;
  /** Tag demandé mais introuvable. */
  readonly missingTag: string | null;
}

const SUPPORTS: Readonly<Record<Supports, string>> = {
  none: 'aucun',
  buildplate: 'depuis le plateau',
  everywhere: 'partout',
};

const PARAMETER_TYPES: Readonly<Record<Parameter['type'], string>> = {
  number: 'Nombre',
  integer: 'Entier',
  boolean: 'Oui ou non',
  string: 'Texte',
  enum: 'Choix',
};

const SPDX_ID = /^[A-Za-z0-9.+-]+$/;

@Component({
  selector: 'op-piece',
  imports: [RouterLink, Icon, ValidationBadge, SlicerMenu, Viewer, ManagePanel, Customizer],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './piece.html',
  styleUrl: './piece.scss',
})
export class PiecePage {
  private readonly api = inject(Api);
  private readonly route = inject(ActivatedRoute);
  private readonly response = inject(RESPONSE_INIT, { optional: true });

  protected readonly data = toSignal(
    combineLatest([this.route.paramMap, this.route.queryParamMap]).pipe(
      switchMap(([params, query]) =>
        loaded(
          this.api
            .pieceBySlug(params.get('host') ?? '', params.get('owner') ?? '', params.get('repo') ?? '')
            .pipe(switchMap((piece) => this.withVersion(piece, query.get('v')))),
        ).pipe(startWith<Loaded<PieceView>>({ state: 'loading' })),
      ),
    ),
    { initialValue: { state: 'loading' } as Loaded<PieceView> },
  );

  /** « hôte/propriétaire/dépôt » de l'adresse (aussi pour une pièce retirée). */
  protected readonly routeSlug = toSignal(
    this.route.paramMap.pipe(
      map((params) => ['host', 'owner', 'repo'].map((key) => params.get(key) ?? '').join('/')),
    ),
    { initialValue: '' },
  );

  protected readonly view = computed(() => {
    const data = this.data();
    return data.state === 'ready' ? data.value : null;
  });
  protected readonly error = computed(() => {
    const data = this.data();
    return data.state === 'error' ? data.error : null;
  });

  protected readonly version = computed(() => this.view()?.version ?? null);
  protected readonly isLatest = computed(() => {
    const view = this.view();
    return !view?.version || view.version.tag === view.piece.latest?.tag;
  });

  protected readonly files = computed(() => {
    const files = this.version()?.files ?? [];
    const byKind = (kind: FileOut['kind']): FileOut | null => files.find((f) => f.kind === kind) ?? null;
    return {
      stl: byKind('stl'),
      threemf: byKind('3mf'),
      png: byKind('png'),
      source: byKind('source'),
      built: files.filter((f) => f.kind !== 'source'),
    };
  });

  protected readonly facts = computed(() => {
    const version = this.version();
    if (!version) return [];
    const slicing = version.validation?.slicing;
    const mesh = version.validation?.mesh;
    const rows: { label: string; value: string }[] = [];
    const size = formatSize(mesh?.size_mm);
    if (size) rows.push({ label: 'Dimensions', value: size });
    const time = formatDuration(slicing?.ok ? slicing.print_time_s : null);
    if (time) rows.push({ label: 'Temps estimé', value: time });
    const grams = formatGrams(slicing?.ok ? slicing.filament_g : null);
    if (grams) rows.push({ label: 'Filament estimé', value: grams });
    if (version.material.length) rows.push({ label: 'Matières conseillées', value: version.material.join(', ') });
    const print = version.print;
    if (print) {
      const parts = [
        print.layer_height_mm ? `couche ${print.layer_height_mm.toLocaleString('fr-FR')} mm` : null,
        print.infill_percent !== null && print.infill_percent !== undefined
          ? `remplissage ${print.infill_percent} %`
          : null,
        print.supports ? `supports : ${SUPPORTS[print.supports]}` : null,
      ].filter((part): part is string => part !== null);
      if (parts.length) rows.push({ label: 'Réglages conseillés', value: parts.join(', ') });
    }
    if (version.tolerance_mm) {
      rows.push({ label: 'Jeu d’assemblage', value: `${version.tolerance_mm.toLocaleString('fr-FR')} mm` });
    }
    return rows;
  });

  protected readonly checks = computed(() => {
    const result = this.version()?.validation;
    if (!result?.mesh) return [];
    const mesh = result.mesh;
    return [
      { ok: mesh.watertight, label: mesh.watertight ? 'Maillage étanche' : 'Maillage non étanche' },
      {
        ok: mesh.winding_consistent,
        label: mesh.winding_consistent ? 'Faces orientées de façon cohérente' : 'Orientation des faces incohérente',
      },
      {
        ok: result.slicing?.ok ?? false,
        label: result.slicing?.ok ? 'Tranchage réussi' : 'Tranchage impossible',
      },
    ];
  });

  protected readonly measures = computed(() => {
    const mesh = this.version()?.validation?.mesh;
    if (!mesh) return [];
    return [
      { label: 'Volume', value: formatVolume(mesh.volume_mm3) ?? '—' },
      { label: 'Triangles', value: mesh.triangles.toLocaleString('fr-FR') },
    ];
  });

  protected readonly licenseUrl = computed(() => {
    const license = this.version()?.license;
    return license && SPDX_ID.test(license) ? `https://spdx.org/licenses/${license}.html` : null;
  });

  /** Le dépôt d'origine ne répond plus depuis plusieurs vérifications. */
  protected readonly sourceMissing = computed(() => this.view()?.piece.source.status === 'missing');
  protected readonly missingSince = computed(() => {
    const since = this.view()?.piece.source.unreachable_since;
    return since ? ` depuis le ${formatDate(since)}` : '';
  });

  protected readonly typeLabels = PARAMETER_TYPES;
  protected readonly upstreamBadge = upstreamBadge;
  protected readonly formatDate = formatDate;
  protected readonly formatBytes = formatBytes;

  constructor() {
    const seo = inject(Seo);
    effect(() => {
      const data = this.data();
      if (data.state === 'ready') {
        const { piece, version } = data.value;
        seo.set({
          title: version?.name ?? piece.name ?? piece.slug,
          description: version?.description ?? piece.description ?? `Pièce ${piece.slug}`,
          path: `/p/${piece.slug}`,
          image: version?.thumbnail_url ?? null,
          noindex: !version,
        });
      } else if (data.state === 'error') {
        if (this.response) {
          const error = data.error;
          this.response.status = error.notFound
            ? 404
            : error.gone
              ? 410
              : error.tooMany
                ? 429
                : 502;
        }
        seo.set({
          title: data.error.notFound
            ? 'Pièce introuvable'
            : data.error.gone
              ? 'Pièce retirée'
              : 'Erreur',
          description: 'Cette pièce n’existe pas ou plus dans le catalogue.',
          path: '/',
          noindex: true,
        });
      }
    });
  }

  protected defaultValue(parameter: Parameter): string {
    const value = parameter.default;
    if (typeof value === 'boolean') return value ? 'oui' : 'non';
    if (typeof value === 'string') return value === '' ? '(vide)' : `« ${value} »`;
    return typeof value === 'number' ? value.toLocaleString('fr-FR') : String(value);
  }

  protected range(parameter: Parameter): string {
    if (parameter.type === 'enum' && Array.isArray(parameter.choices)) {
      return parameter.choices.map((choice) => String(choice)).join(', ');
    }
    const min = typeof parameter.min === 'number' ? parameter.min.toLocaleString('fr-FR') : null;
    const max = typeof parameter.max === 'number' ? parameter.max.toLocaleString('fr-FR') : null;
    if (min !== null && max !== null) return `${min} à ${max}`;
    if (min !== null) return `au moins ${min}`;
    if (max !== null) return `au plus ${max}`;
    return '—';
  }

  private withVersion(piece: PieceDetail, tag: string | null) {
    if (!tag || !piece.latest || tag === piece.latest.tag) {
      return of<PieceView>({ piece, version: piece.latest ?? null, missingTag: null });
    }
    return this.api.version(piece.id, tag).pipe(
      map((version): PieceView => ({ piece, version, missingTag: null })),
      catchError((error: unknown) =>
        error instanceof ApiError && error.notFound
          ? of<PieceView>({ piece, version: piece.latest ?? null, missingTag: tag })
          : throwError(() => error),
      ),
    );
  }
}
