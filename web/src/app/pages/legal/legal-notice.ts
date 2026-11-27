import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Seo } from '../../core/seo';
import { SITE_CONFIG } from '../../core/site-config';
import { LEGAL_UPDATED, LegalContact } from './contact';

@Component({
  selector: 'op-legal-notice',
  imports: [RouterLink, LegalContact],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './legal.scss',
  template: `
    <article class="page legal">
      <h1>Mentions légales</h1>
      <p class="legal__updated">Mises à jour le {{ updated }}.</p>

      <h2>Éditeur</h2>
      @if (config.publisher; as publisher) {
        <p>{{ publisher }}</p>
      } @else {
        <p>
          Ce site est édité par un particulier, à titre non professionnel et sans activité
          commerciale. Conformément à la loi pour la confiance dans l'économie numérique (LCEN), il a
          communiqué son identité à l'hébergeur du site.
        </p>
      }
      <p>Contact : <op-legal-contact /></p>

      <h2>Hébergeur</h2>
      @if (config.hosting; as hosting) {
        <p>{{ hosting }}</p>
      } @else {
        <p>Hébergeur non renseigné.</p>
      }

      <h2>Contenus</h2>
      <p>
        Les pièces du catalogue appartiennent à leurs auteurs. Chacune vient d'un dépôt git public,
        sur une forge choisie par son auteur, et reste soumise à la licence indiquée sur sa fiche.
        OpenParts en garde une copie de la source, construit les fichiers à imprimer et les met à
        disposition, sans en modifier le contenu.
      </p>
      <p>
        Le logiciel de la plateforme est libre, sous licence AGPL-3.0 :
        <a [href]="config.sourceUrl" rel="noopener">code source</a>.
      </p>

      <h2>Signaler un contenu</h2>
      <p>
        Pour signaler une pièce illicite ou qui porte atteinte à vos droits, écrivez à
        <op-legal-contact /> en indiquant l'adresse de la fiche, le motif et, si vous agissez pour
        le compte d'un tiers, à quel titre. La procédure est décrite dans les
        <a routerLink="/conditions">conditions d'utilisation</a>.
      </p>

      <h2>Données personnelles</h2>
      <p>
        Voir la <a routerLink="/confidentialite">politique de confidentialité</a>.
      </p>
    </article>
  `,
})
export class LegalNoticePage {
  protected readonly config = inject(SITE_CONFIG);
  protected readonly updated = LEGAL_UPDATED;

  constructor() {
    inject(Seo).set({
      title: 'Mentions légales',
      description: 'Éditeur, hébergeur et contact du site OpenParts.',
      path: '/mentions-legales',
    });
  }
}
