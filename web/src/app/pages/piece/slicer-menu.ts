import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  computed,
  inject,
  input,
  viewChild,
} from '@angular/core';

import { SLICERS, slicerLink } from '../../core/slicers';
import { Icon } from '../../shared/icon';
import { TrackClick } from '../../shared/track-click';

/**
 * Menu « Ouvrir dans le trancheur » : un lien d'application par trancheur.
 * Élément <details> natif : utilisable au clavier et sans JavaScript.
 */
@Component({
  selector: 'op-slicer-menu',
  imports: [Icon, TrackClick],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './slicer-menu.scss',
  host: {
    '(document:click)': 'closeOnOutside($event)',
    '(keydown.escape)': 'close(true)',
  },
  template: `
    <details class="menu" #menu>
      <summary class="button menu__summary">
        <op-icon name="external" />
        <ng-container i18n="@@slicer.open">
        Ouvrir dans le trancheur
        </ng-container>
        <op-icon class="menu__chevron" name="chevron" />
      </summary>
      <div class="menu__panel">
        <ul class="menu__list">
          @for (item of links(); track item.id) {
            <li>
              <a
                class="menu__item"
                [href]="item.href"
                [opTrackClick]="fileId()"
                opTrackAction="slicer"
                (click)="close(false)"
                >{{ item.name }}</a
              >
            </li>
          }
        </ul>
        <p class="menu__note" i18n="@@slicer.note">
          Le trancheur doit être installé sur cet appareil. PrusaSlicer n'ouvre que les liens des
          sites qu'il a approuvés : s'il refuse,
          <a [href]="fileUrl()" [opTrackClick]="fileId()" download>téléchargez le 3MF</a> et ouvrez-le.
        </p>
      </div>
    </details>
  `,
})
export class SlicerMenu {
  /** Adresse publique du fichier 3MF. */
  readonly fileUrl = input.required<string>();
  /** Identifiant du fichier, pour compter les ouvertures (facultatif). */
  readonly fileId = input<string | null>(null);

  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly menu = viewChild.required<ElementRef<HTMLDetailsElement>>('menu');

  protected readonly links = computed(() =>
    SLICERS.flatMap((slicer) => {
      const href = slicerLink(slicer, this.fileUrl());
      return href ? [{ id: slicer.id, name: slicer.name, href }] : [];
    }),
  );

  protected close(focusSummary: boolean): void {
    const menu = this.menu().nativeElement;
    if (!menu.open) return;
    menu.open = false;
    if (focusSummary) {
      menu.querySelector('summary')?.focus();
    }
  }

  protected closeOnOutside(event: MouseEvent): void {
    if (!this.host.nativeElement.contains(event.target as Node)) {
      this.close(false);
    }
  }
}
