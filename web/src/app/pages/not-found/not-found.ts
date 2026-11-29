import { ChangeDetectionStrategy, Component, RESPONSE_INIT, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Seo } from '../../core/seo';
import { SearchBox } from '../../shared/search-box';

@Component({
  selector: 'op-not-found',
  imports: [RouterLink, SearchBox],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    .lost {
      display: grid;
      gap: var(--space-4);
      max-width: 40rem;
      padding-block: var(--space-8);
    }
  `,
  template: `
    <div class="page lost">
      <h1 i18n="@@notfound.title">Page introuvable</h1>
      <p class="muted" i18n="@@notfound.text">Cette adresse ne correspond à aucune page. Cherchez une pièce :</p>
      <op-search-box inputId="recherche-404" />
      <p><a routerLink="/" i18n="@@notfound.backHome">Retour à l'accueil</a></p>
    </div>
  `,
})
export class NotFoundPage {
  constructor() {
    const response = inject(RESPONSE_INIT, { optional: true });
    if (response) {
      response.status = 404;
    }
    inject(Seo).set({
      title: $localize`:@@notfound.seo.title:Page introuvable`,
      description: $localize`:@@notfound.seo.description:Cette page n’existe pas.`,
      path: '/',
      noindex: true,
    });
  }
}
