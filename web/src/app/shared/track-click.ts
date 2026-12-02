import { Directive, inject, input } from '@angular/core';

import { Api, ClickAction } from '../core/api';

/**
 * Compte les clics sur un lien de fichier : `<a [href]="f.url" [opTrackClick]="f.id">`.
 * Le lien fonctionne normalement ; le clic est signalé à l'API en arrière-plan.
 */
@Directive({
  selector: 'a[opTrackClick]',
  host: { '(click)': 'record()' },
})
export class TrackClick {
  /** Identifiant du fichier (`null` : rien n'est compté). */
  readonly opTrackClick = input.required<string | null | undefined>();
  readonly opTrackAction = input<ClickAction>('download');

  private readonly api = inject(Api);

  protected record(): void {
    const id = this.opTrackClick();
    if (id) this.api.recordClick(id, this.opTrackAction());
  }
}
