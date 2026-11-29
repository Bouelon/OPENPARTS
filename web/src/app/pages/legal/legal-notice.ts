import { ChangeDetectionStrategy, Component, LOCALE_ID, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Seo } from '../../core/seo';
import { SITE_CONFIG } from '../../core/site-config';
import { DEFAULT_LANGUAGE, languageOf } from '../../core/i18n';
import { LEGAL_UPDATED, LegalContact } from './contact';

@Component({
  selector: 'op-legal-notice',
  imports: [RouterLink, LegalContact],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './legal.scss',
  template: `
    <article class="page legal">
      <h1 i18n="@@legal.notice.title">Mentions légales</h1>
      <p class="legal__updated" i18n="@@legal.notice.updated">Mises à jour le {{ updated }}.</p>
      @if (translated) {
        <p class="legal__updated" i18n="@@legal.translationNote">Cette page est une traduction fournie pour information ; la version française fait foi.</p>
      }

      <h2 i18n="@@legal.notice.publisher.heading">Éditeur</h2>
      @if (config.publisher; as publisher) {
        <p>{{ publisher }}</p>
      } @else {
        <p i18n="@@legal.notice.publisher.individual">
          Ce site est édité par un particulier, à titre non professionnel et sans activité
          commerciale. Conformément à la loi pour la confiance dans l'économie numérique (LCEN), il a
          communiqué son identité à l'hébergeur du site.
        </p>
      }
      <p i18n="@@legal.notice.contact">Contact : <op-legal-contact /></p>

      <h2 i18n="@@legal.notice.hosting.heading">Hébergeur</h2>
      @if (config.hosting; as hosting) {
        <p>{{ hosting }}</p>
      } @else {
        <p i18n="@@legal.notice.hosting.missing">Hébergeur non renseigné.</p>
      }

      <h2 i18n="@@legal.notice.contents.heading">Contenus</h2>
      <p i18n="@@legal.notice.contents.copyright">
        Les pièces du catalogue appartiennent à leurs auteurs. Chacune vient d'un dépôt git public,
        sur une forge choisie par son auteur, et reste soumise à la licence indiquée sur sa fiche.
        OpenParts en garde une copie de la source, construit les fichiers à imprimer et les met à
        disposition, sans en modifier le contenu.
      </p>
      <p i18n="@@legal.notice.contents.software">
        Le logiciel de la plateforme est libre, sous licence AGPL-3.0 :
        <a [href]="config.sourceUrl" rel="noopener">code source</a>.
      </p>

      <h2 i18n="@@legal.notice.report.heading">Signaler un contenu</h2>
      <p i18n="@@legal.notice.report.body">
        Pour signaler une pièce illicite ou qui porte atteinte à vos droits, écrivez à
        <op-legal-contact /> en indiquant l'adresse de la fiche, le motif et, si vous agissez pour
        le compte d'un tiers, à quel titre. La procédure est décrite dans les
        <a routerLink="/conditions">conditions d'utilisation</a>.
      </p>

      <h2 i18n="@@legal.notice.personalData.heading">Données personnelles</h2>
      <p i18n="@@legal.notice.personalData.body">
        Voir la <a routerLink="/confidentialite">politique de confidentialité</a>.
      </p>
    </article>
  `,
})
export class LegalNoticePage {
  protected readonly config = inject(SITE_CONFIG);
  protected readonly updated = LEGAL_UPDATED;
  /** Hors du français, les textes légaux sont une traduction : la version française fait foi. */
  protected readonly translated = languageOf(inject(LOCALE_ID)) !== DEFAULT_LANGUAGE;

  constructor() {
    inject(Seo).set({
      title: $localize`:@@legal.notice.seo.title:Mentions légales`,
      description: $localize`:@@legal.notice.seo.description:Éditeur, hébergeur et contact du site OpenParts.`,
      path: '/mentions-legales',
    });
  }
}
