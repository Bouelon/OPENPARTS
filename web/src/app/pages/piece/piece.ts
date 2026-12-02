import {
  ChangeDetectionStrategy,
  Component,
  LOCALE_ID,
  RESPONSE_INIT,
  computed,
  effect,
  inject,
} from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { catchError, combineLatest, map, of, startWith, switchMap, throwError } from 'rxjs';

import type {
  FileOut,
  Parameter,
  PieceDetail,
  SimilarCard,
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
  localeTag,
} from '../../core/format';
import { recommendationLabels } from '../../core/recommendations';
import { languageOf, translatedDescription, translatedName } from '../../core/i18n';
import { Seo } from '../../core/seo';
import { upstreamBadge } from '../../core/upstream';
import { Icon } from '../../shared/icon';
import { PieceCard } from '../../shared/piece-card';
import { TrackClick } from '../../shared/track-click';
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
  none: $localize`:@@piece.supports.none:aucun`,
  buildplate: $localize`:@@piece.supports.buildplate:depuis le plateau`,
  everywhere: $localize`:@@piece.supports.everywhere:partout`,
};

const PARAMETER_TYPES: Readonly<Record<Parameter['type'], string>> = {
  number: $localize`:@@piece.parameter-type.number:Nombre`,
  integer: $localize`:@@piece.parameter-type.integer:Entier`,
  boolean: $localize`:@@piece.parameter-type.boolean:Oui ou non`,
  string: $localize`:@@piece.parameter-type.string:Texte`,
  enum: $localize`:@@piece.parameter-type.enum:Choix`,
};

const SPDX_ID = /^[A-Za-z0-9.+-]+$/;

@Component({
  selector: 'op-piece',
  imports: [RouterLink, Icon, ValidationBadge, SlicerMenu, Viewer, ManagePanel, Customizer, PieceCard, TrackClick],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './piece.html',
  styleUrl: './piece.scss',
})
export class PiecePage {
  private readonly api = inject(Api);
  private readonly route = inject(ActivatedRoute);
  private readonly response = inject(RESPONSE_INIT, { optional: true });
  private readonly language = languageOf(inject(LOCALE_ID));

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

  /** Pièces qui ressemblent à celle-ci (aspect de la vignette) ; vide en cas d'erreur. */
  protected readonly similar = toSignal(
    toObservable(computed(() => this.view()?.piece.id ?? null)).pipe(
      switchMap((id) =>
        id ? this.api.similar(id).pipe(catchError(() => of<SimilarCard[]>([]))) : of<SimilarCard[]>([]),
      ),
    ),
    { initialValue: [] as SimilarCard[] },
  );
  /** Nom et description dans la langue du site (traduction du manifeste s'il y en a une). */
  protected readonly title = computed(() => {
    const view = this.view();
    return view ? this.titleOf(view.piece, view.version) : '';
  });
  protected readonly description = computed(() => {
    const version = this.version();
    return version ? translatedDescription(version, this.language) : null;
  });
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
    if (size) rows.push({ label: $localize`:@@piece.facts.dimensions:Dimensions`, value: size });
    const time = formatDuration(slicing?.ok ? slicing.print_time_s : null);
    if (time) rows.push({ label: $localize`:@@piece.facts.print-time:Temps estimé`, value: time });
    const grams = formatGrams(slicing?.ok ? slicing.filament_g : null);
    if (grams) rows.push({ label: $localize`:@@piece.facts.filament:Filament estimé`, value: grams });
    const labels = recommendationLabels(version.recommended_by);
    if (version.material.length) rows.push({ label: labels.materials, value: version.material.join(', ') });
    const print = version.print;
    if (print) {
      const parts = [
        print.layer_height_mm ? $localize`:@@piece.facts.layer-height:couche ${print.layer_height_mm.toLocaleString(localeTag())}:height: mm` : null,
        print.infill_percent !== null && print.infill_percent !== undefined
          ? $localize`:@@piece.facts.infill:remplissage ${print.infill_percent}:percent: %`
          : null,
        print.supports ? $localize`:@@piece.facts.supports:supports : ${SUPPORTS[print.supports]}:supports:` : null,
      ].filter((part): part is string => part !== null);
      if (parts.length) rows.push({ label: labels.print, value: parts.join(', ') });
    }
    if (version.tolerance_mm) {
      rows.push({
        label: $localize`:@@piece.facts.tolerance:Jeu d’assemblage`,
        value: $localize`:@@piece.facts.tolerance-value:${version.tolerance_mm.toLocaleString(localeTag())}:tolerance: mm`,
      });
    }
    return rows;
  });

  protected readonly checks = computed(() => {
    const result = this.version()?.validation;
    if (!result?.mesh) return [];
    const mesh = result.mesh;
    return [
      { ok: mesh.watertight, label: mesh.watertight
          ? $localize`:@@piece.checks.watertight:Maillage étanche`
          : $localize`:@@piece.checks.not-watertight:Maillage non étanche`,
      },
      {
        ok: mesh.winding_consistent,
        label: mesh.winding_consistent
          ? $localize`:@@piece.checks.winding-ok:Faces orientées de façon cohérente`
          : $localize`:@@piece.checks.winding-bad:Orientation des faces incohérente`,
      },
      {
        ok: result.slicing?.ok ?? false,
        label: result.slicing?.ok
          ? $localize`:@@piece.checks.slicing-ok:Tranchage réussi`
          : $localize`:@@piece.checks.slicing-failed:Tranchage impossible`,
      },
    ];
  });

  protected readonly measures = computed(() => {
    const mesh = this.version()?.validation?.mesh;
    if (!mesh) return [];
    return [
      { label: $localize`:@@piece.measures.volume:Volume`, value: formatVolume(mesh.volume_mm3) ?? '—' },
      { label: $localize`:@@piece.measures.triangles:Triangles`, value: mesh.triangles.toLocaleString(localeTag()) },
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
    return since ? $localize`:@@piece.notice.missing-since: depuis le ${formatDate(since)}:date:` : '';
  });

  protected readonly typeLabels = PARAMETER_TYPES;
  protected readonly upstreamBadge = upstreamBadge;
  protected readonly formatDate = formatDate;
  protected readonly formatBytes = formatBytes;

  private titleOf(piece: PieceDetail, version: VersionDetail | null): string {
    return (
      (version && translatedName(version, this.language)) ??
      translatedName(piece, this.language) ??
      piece.slug
    );
  }

  constructor() {
    const seo = inject(Seo);
    effect(() => {
      const data = this.data();
      if (data.state === 'ready') {
        const { piece, version } = data.value;
        seo.set({
          title: this.titleOf(piece, version),
          description:
            (version && translatedDescription(version, this.language)) ??
            translatedDescription(piece, this.language) ??
            $localize`:@@piece.seo.default-description:Pièce ${piece.slug}:slug:`,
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
            ? $localize`:@@piece.seo.not-found-title:Pièce introuvable`
            : data.error.gone
              ? $localize`:@@piece.seo.gone-title:Pièce retirée`
              : $localize`:@@piece.seo.error-title:Erreur`,
          description: $localize`:@@piece.seo.error-description:Cette pièce n’existe pas ou plus dans le catalogue.`,
          path: '/',
          noindex: true,
        });
      }
    });
  }

  protected defaultValue(parameter: Parameter): string {
    const value = parameter.default;
    if (typeof value === 'boolean') return value ? $localize`:@@piece.parameter-value.yes:oui` : $localize`:@@piece.parameter-value.no:non`;
    if (typeof value === 'string') return value === ''
        ? $localize`:@@piece.parameter-value.empty:(vide)`
        : $localize`:@@piece.parameter-value.quoted:« ${value}:value: »`;
    return typeof value === 'number' ? value.toLocaleString(localeTag()) : String(value);
  }

  protected range(parameter: Parameter): string {
    if (parameter.type === 'enum' && Array.isArray(parameter.choices)) {
      return parameter.choices.map((choice) => String(choice)).join(', ');
    }
    const min = typeof parameter.min === 'number' ? parameter.min.toLocaleString(localeTag()) : null;
    const max = typeof parameter.max === 'number' ? parameter.max.toLocaleString(localeTag()) : null;
    if (min !== null && max !== null) return $localize`:@@piece.parameter-range.between:${min}:min: à ${max}:max:`;
    if (min !== null) return $localize`:@@piece.parameter-range.min:au moins ${min}:min:`;
    if (max !== null) return $localize`:@@piece.parameter-range.max:au plus ${max}:max:`;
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
