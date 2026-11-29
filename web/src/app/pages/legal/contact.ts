import { ChangeDetectionStrategy, Component, inject } from '@angular/core';

import { SITE_CONFIG } from '../../core/site-config';

/** Adresse de contact de l'éditeur, en lien « mailto: ». */
@Component({
  selector: 'op-legal-contact',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (config.contactEmail; as email) {
      <a [href]="'mailto:' + email">{{ email }}</a>
    } @else {
      <span i18n="@@legal.contact.fallback">l'adresse indiquée par l'hébergeur du site</span>
    }
  `,
})
export class LegalContact {
  protected readonly config = inject(SITE_CONFIG);
}

/** Date de la dernière mise à jour des trois textes. */
export const LEGAL_UPDATED = $localize`:@@legal.updatedDate:27 novembre 2026`;
