import { ChangeDetectionStrategy, Component, computed, inject, input, LOCALE_ID } from '@angular/core';
import { RouterLink } from '@angular/router';

import type { PieceCard as PieceCardData } from '../api/generated';
import { formatDuration, formatGrams } from '../core/format';
import { languageOf, translatedName } from '../core/i18n';
import { Icon } from './icon';
import { ValidationBadge } from './validation-badge';

/** Carte d'une pièce dans une grille : vignette, nom, verdict, estimation d'impression. */
@Component({
  selector: 'op-piece-card',
  imports: [RouterLink, Icon, ValidationBadge],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './piece-card.scss',
  template: `
    @let p = piece();
    <article class="card">
      <div class="card__media">
        @if (p.thumbnail_url) {
          <img
            [src]="p.thumbnail_url"
            alt=""
            width="512"
            height="512"
            [attr.loading]="eager() ? 'eager' : 'lazy'"
            decoding="async"
          />
        } @else {
          <div class="card__placeholder"><op-icon name="cube" style="--icon-size: 2.5rem" /></div>
        }
      </div>
      <div class="card__body">
        <h3 class="card__title">
          <a class="card__link" [routerLink]="link()">{{ name() }}</a>
        </h3>
        <p class="card__meta muted">
          <span class="mono">{{ p.latest_version }}</span>
          @if (p.materials.length) {
            · {{ p.materials.slice(0, 3).join(', ') }}
          }
        </p>
        <div class="card__facts">
          <op-validation-badge [validated]="p.validated" />
          @if (time(); as t) {
            <span class="card__fact num"><op-icon name="clock" />{{ t }}</span>
          }
          @if (grams(); as g) {
            <span class="card__fact num"><op-icon name="spool" />{{ g }}</span>
          }
        </div>
      </div>
    </article>
  `,
})
export class PieceCard {
  readonly piece = input.required<PieceCardData>();
  /** Vignette chargée tout de suite (cartes visibles au premier écran). */
  readonly eager = input(false);

  private readonly language = languageOf(inject(LOCALE_ID));

  protected readonly name = computed(() => translatedName(this.piece(), this.language));
  protected readonly link = computed(() => ['/p', ...this.piece().slug.split('/')]);
  protected readonly time = computed(() => formatDuration(this.piece().print_time_s));
  protected readonly grams = computed(() => formatGrams(this.piece().filament_g));
}
