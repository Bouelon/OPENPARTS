import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  inject,
  input,
  linkedSignal,
  signal,
} from '@angular/core';

import type { FileOut, Parameter, VariantOut } from '../../api/generated';
import { ApiError } from '../../core/api';
import { formatBytes, formatDuration, formatGrams, formatSize, localeTag } from '../../core/format';
import {
  type ParameterValue,
  type ParameterValues,
  Variants,
  defaultValues,
  parseValue,
  sliderStep,
  valueProblem,
} from '../../core/variants';
import { Icon } from '../../shared/icon';
import { TrackClick } from '../../shared/track-click';
import { ValidationBadge } from '../../shared/validation-badge';
import { SlicerMenu } from './slicer-menu';
import { Viewer } from './viewer';

const POLL_MS = 2000;

/** Plage permise, en toutes lettres (« De 20 à 120. »). */
export function rangeText(parameter: Parameter): string {
  if (parameter.type !== 'number' && parameter.type !== 'integer') return '';
  const show = (value: number) => value.toLocaleString(localeTag());
  const { min, max } = parameter;
  if (typeof min === 'number' && typeof max === 'number') return $localize`:@@customizer.range.between:De ${show(min)}:min: à ${show(max)}:max:.`;
  if (typeof min === 'number') return $localize`:@@customizer.range.min:Au moins ${show(min)}:min:.`;
  if (typeof max === 'number') return $localize`:@@customizer.range.max:Au plus ${show(max)}:max:.`;
  return '';
}
/** Attente maximale d'une variante (construction et validation) : 3 minutes. */
const MAX_POLLS = 90;

/**
 * Personnalisateur : le visiteur règle les paramètres déclarés par le manifeste,
 * la plateforme construit la variante dans son bac à sable (comme la version
 * elle-même), la valide, puis propose ses fichiers. Les variantes déjà
 * construites sont servies tout de suite.
 */
@Component({
  selector: 'op-customizer',
  imports: [Icon, SlicerMenu, TrackClick, ValidationBadge, Viewer],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './customizer.scss',
  template: `
    <div class="customizer">
      <form class="customizer__form" (submit)="generate($event)" novalidate>
        @for (parameter of parameters(); track parameter.name) {
          @let value = values()[parameter.name];
          @let problem = problems()[parameter.name];
          <div class="field" [class.field--inline]="parameter.type === 'boolean'">
            @switch (parameter.type) {
              @case ('boolean') {
                <input
                  type="checkbox"
                  [id]="fieldId(parameter)"
                  [checked]="value === true"
                  (change)="setChecked(parameter, $event)"
                />
                <label [for]="fieldId(parameter)"><code>{{ parameter.name }}</code></label>
              }
              @case ('enum') {
                <label [for]="fieldId(parameter)"><code>{{ parameter.name }}</code></label>
                <select [id]="fieldId(parameter)" (change)="setText(parameter, $event)">
                  @for (choice of parameter.choices ?? []; track choice) {
                    <option [value]="choice" [selected]="choice === value">{{ choice }}</option>
                  }
                </select>
              }
              @case ('string') {
                <label [for]="fieldId(parameter)"><code>{{ parameter.name }}</code></label>
                <input
                  type="text"
                  maxlength="200"
                  [id]="fieldId(parameter)"
                  [value]="value"
                  (input)="setText(parameter, $event)"
                />
              }
              @default {
                <label [for]="fieldId(parameter)"><code>{{ parameter.name }}</code></label>
                <div class="field__number">
                  @if (hasRange(parameter)) {
                    <input
                      type="range"
                      tabindex="-1"
                      aria-hidden="true"
                      [min]="parameter.min"
                      [max]="parameter.max"
                      [step]="step(parameter)"
                      [value]="value"
                      (input)="setText(parameter, $event)"
                    />
                  }
                  <input
                    type="number"
                    inputmode="decimal"
                    [id]="fieldId(parameter)"
                    [attr.min]="parameter.min ?? null"
                    [attr.max]="parameter.max ?? null"
                    [step]="parameter.type === 'integer' ? 1 : 'any'"
                    [value]="value"
                    [attr.aria-invalid]="problem ? 'true' : null"
                    [attr.aria-describedby]="problem ? fieldId(parameter) + '-erreur' : null"
                    (input)="setText(parameter, $event)"
                  />
                </div>
              }
            }
            @if (help(parameter); as text) {
              <p class="field__help">{{ text }}</p>
            }
            @if (problem) {
              <p class="field__error" [id]="fieldId(parameter) + '-erreur'">{{ problem }}</p>
            }
          </div>
        }
        <p class="customizer__note" i18n="@@customizer.untested">
          Les valeurs éloignées de celles par défaut n'ont pas toujours été essayées par l'auteur :
          vérifiez la pièce (dimensions, solidité) avant de vous en servir.
        </p>
        <div class="customizer__actions">
          <button
            type="submit"
            class="button button--primary"
            [disabled]="busy() || invalid()"
            i18n="@@customizer.generate"
          >
            <op-icon name="cube" /> Générer cette variante
          </button>
          <button
            type="button"
            class="button"
            [disabled]="busy() || isDefault()"
            (click)="reset()"
            i18n="@@customizer.reset"
          >
            <op-icon name="reset" /> Valeurs par défaut
          </button>
        </div>
      </form>

      <div class="customizer__result" aria-live="polite">
        @if (message(); as text) {
          <p class="notice" [class.notice--warning]="failed()" role="status">
            <op-icon [name]="failed() ? 'alert' : 'clock'" /><span>{{ text }}</span>
          </p>
        }
        @if (ready(); as variant) {
          @for (item of [variant]; track item.parameters_hash) {
            <op-viewer
              [name]="variantName()"
              [stlUrl]="fileOf(item, 'stl')?.url ?? null"
              [thumbnailUrl]="fileOf(item, 'png')?.url ?? null"
            />
          }
          <div class="customizer__summary">
            <op-validation-badge [validated]="variant.validation?.passed ?? null" />
            @if (facts().length) {
              <dl class="facts">
                @for (fact of facts(); track fact.label) {
                  <div class="facts__row">
                    <dt>{{ fact.label }}</dt>
                    <dd class="num">{{ fact.value }}</dd>
                  </div>
                }
              </dl>
            }
            @if (fileOf(variant, '3mf'); as threemf) {
              <div class="customizer__actions">
                <a class="button button--primary" [href]="threemf.url" [opTrackClick]="threemf.id" download i18n="@@customizer.download-3mf">
                  <op-icon name="download" /> Télécharger le 3MF
                </a>
                <op-slicer-menu [fileUrl]="threemf.url" [fileId]="threemf.id" />
              </div>
            }
            @if (fileOf(variant, 'stl'); as stl) {
              <p class="small">
                <a [href]="stl.url" [opTrackClick]="stl.id" download>{{ stl.filename }}</a>
                <span class="muted num"> · {{ formatBytes(stl.size_bytes) }}</span>
              </p>
            }
          </div>
        } @else if (!message()) {
          <p class="muted small customizer__intro" i18n="@@customizer.intro">
            Réglez les valeurs, puis générez la variante : elle est construite par OpenParts
            avec le même OpenSCAD que la version d'origine, vérifiée, puis proposée au
            téléchargement et au trancheur. Une variante déjà demandée est servie tout de suite.
          </p>
        }
      </div>
    </div>
  `,
})
export class Customizer {
  readonly pieceId = input.required<string>();
  readonly tag = input.required<string>();
  readonly name = input.required<string>();
  readonly parameters = input.required<readonly Parameter[]>();

  private readonly variants = inject(Variants);
  private readonly destroyRef = inject(DestroyRef);

  /** Valeurs saisies ; revient aux valeurs par défaut quand la version change. */
  protected readonly values = linkedSignal<ParameterValues>(() => defaultValues(this.parameters()));
  /** Saisies illisibles, par paramètre (la dernière valeur lisible reste dans values). */
  private readonly unreadable = signal<Readonly<Record<string, boolean>>>({});
  protected readonly variant = signal<VariantOut | null>(null);
  protected readonly busy = signal(false);
  protected readonly message = signal<string | null>(null);
  protected readonly failed = signal(false);
  protected readonly formatBytes = formatBytes;
  /** Nom affiché par la visionneuse de la variante. */
  protected readonly variantName = computed(
    () => $localize`:@@customizer.variant-name:${this.name()}:name: (variante)`,
  );

  protected readonly problems = computed(() => {
    const values = this.values();
    const unreadable = this.unreadable();
    const problems: Record<string, string> = {};
    for (const parameter of this.parameters()) {
      const problem = unreadable[parameter.name]
        ? $localize`:@@customizer.unreadable-value:valeur illisible`
        : valueProblem(parameter, values[parameter.name] ?? null);
      if (problem) problems[parameter.name] = problem;
    }
    return problems;
  });
  protected readonly invalid = computed(() => Object.keys(this.problems()).length > 0);
  protected readonly isDefault = computed(() => {
    const defaults = defaultValues(this.parameters());
    const values = this.values();
    return Object.keys(defaults).every((key) => defaults[key] === values[key]);
  });
  protected readonly ready = computed(() => {
    const variant = this.variant();
    return variant?.status === 'ready' ? variant : null;
  });
  protected readonly facts = computed(() => {
    const validation = this.ready()?.validation;
    const slicing = validation?.slicing;
    const rows: { label: string; value: string }[] = [];
    const size = formatSize(validation?.mesh?.size_mm);
    if (size) rows.push({ label: $localize`:@@customizer.facts.dimensions:Dimensions`, value: size });
    const time = formatDuration(slicing?.ok ? slicing.print_time_s : null);
    if (time) rows.push({ label: $localize`:@@customizer.facts.print-time:Temps estimé`, value: time });
    const grams = formatGrams(slicing?.ok ? slicing.filament_g : null);
    if (grams) rows.push({ label: $localize`:@@customizer.facts.filament:Filament estimé`, value: grams });
    return rows;
  });

  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    this.destroyRef.onDestroy(() => this.stop());
  }

  protected fieldId(parameter: Parameter): string {
    return `parametre-${parameter.name}`;
  }

  /** Aide d'un champ : description de l'auteur, puis plage permise. */
  protected help(parameter: Parameter): string {
    return [parameter.description, rangeText(parameter)].filter(Boolean).join(' ');
  }

  protected hasRange(parameter: Parameter): boolean {
    return typeof parameter.min === 'number' && typeof parameter.max === 'number';
  }

  protected step(parameter: Parameter): number {
    return sliderStep(parameter);
  }

  protected fileOf(variant: VariantOut, kind: FileOut['kind']): FileOut | null {
    return variant.files.find((file) => file.kind === kind) ?? null;
  }

  protected setText(parameter: Parameter, event: Event): void {
    const target = event.target as HTMLInputElement | HTMLSelectElement;
    this.set(parameter, parseValue(parameter, target.value));
  }

  protected setChecked(parameter: Parameter, event: Event): void {
    this.set(parameter, (event.target as HTMLInputElement).checked);
  }

  protected reset(): void {
    this.values.set(defaultValues(this.parameters()));
    this.unreadable.set({});
  }

  protected generate(event: Event): void {
    event.preventDefault();
    if (this.busy() || this.invalid()) return;
    this.stop();
    this.busy.set(true);
    this.failed.set(false);
    this.variant.set(null);
    this.message.set($localize`:@@customizer.status.sent:Demande envoyée…`);
    this.variants.request(this.pieceId(), this.tag(), this.values()).subscribe({
      next: (variant) => this.follow(variant, MAX_POLLS),
      error: (error: unknown) => this.fail(error),
    });
  }

  private set(parameter: Parameter, value: ParameterValue | null): void {
    this.unreadable.update((current) => ({ ...current, [parameter.name]: value === null }));
    if (value !== null) {
      this.values.update((current) => ({ ...current, [parameter.name]: value }));
    }
  }

  /** Affiche l'état, et relit la variante tant qu'elle n'est pas terminée. */
  private follow(variant: VariantOut, remaining: number): void {
    this.variant.set(variant);
    if (variant.status === 'failed') {
      this.failed.set(true);
      this.busy.set(false);
      const reason = variant.error ?? $localize`:@@customizer.status.unknown-error:erreur inconnue`;
      this.message.set(
        $localize`:@@customizer.status.build-failed:La construction de cette variante a échoué : ${reason}:reason:.`,
      );
      return;
    }
    const validating =
      variant.status === 'ready' &&
      (!variant.validation || ['queued', 'running'].includes(variant.validation.status));
    if (variant.status === 'ready') {
      this.busy.set(false);
      this.message.set(
        validating
          ? $localize`:@@customizer.status.estimating:Variante prête. Estimation de l’impression en cours…`
          : null,
      );
    } else {
      this.message.set(
        variant.build?.status === 'running'
          ? $localize`:@@customizer.status.building:Construction de la variante en cours…`
          : $localize`:@@customizer.status.queued:Variante en file d’attente…`,
      );
    }
    if (variant.status === 'ready' && !validating) return;
    if (remaining <= 0) {
      this.busy.set(false);
      this.message.set(
        variant.status === 'ready'
          ? null
          : $localize`:@@customizer.status.timeout:La variante prend du temps : réessayez dans un instant.`,
      );
      return;
    }
    this.timer = setTimeout(() => {
      this.variants.get(this.pieceId(), this.tag(), variant.parameters_hash).subscribe({
        next: (next) => this.follow(next, remaining - 1),
        error: (error: unknown) => this.fail(error),
      });
    }, POLL_MS);
  }

  private fail(error: unknown): void {
    this.busy.set(false);
    this.failed.set(true);
    if (error instanceof ApiError && error.status === 429) {
      this.message.set(
        $localize`:@@customizer.status.too-many:Vous avez demandé beaucoup de variantes : réessayez un peu plus tard.`,
      );
    } else {
      this.message.set(
        error instanceof ApiError
          ? $localize`:@@customizer.status.api-error:Impossible : ${error.message}:detail:.`
          : $localize`:@@customizer.status.unexpected-error:Erreur inattendue.`,
      );
    }
  }

  private stop(): void {
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
  }
}
