import { ChangeDetectionStrategy, Component, LOCALE_ID, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Seo } from '../../core/seo';
import { DEFAULT_LANGUAGE, languageOf } from '../../core/i18n';
import { LEGAL_UPDATED, LegalContact } from './contact';

@Component({
  selector: 'op-terms',
  imports: [RouterLink, LegalContact],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './legal.scss',
  template: `
    <article class="page legal">
      <h1 i18n="@@legal.terms.title">Conditions d'utilisation</h1>
      <p class="legal__updated" i18n="@@legal.terms.updated">Mises à jour le {{ updated }}.</p>
      @if (translated) {
        <p class="legal__updated" i18n="@@legal.translationNote">Cette page est une traduction fournie pour information ; la version française fait foi.</p>
      }

      <h2 i18n="@@legal.terms.service.heading">Le service</h2>
      <p i18n="@@legal.terms.service.body">
        OpenParts est un catalogue gratuit de pièces imprimables en 3D. Chaque pièce vient d'un dépôt
        git public qui contient sa source OpenSCAD ; la plateforme la construit, la vérifie et
        propose les fichiers à imprimer. Utiliser le site vaut acceptation de ces conditions.
      </p>

      <h2 i18n="@@legal.terms.publish.heading">Publier une pièce</h2>
      <p i18n="@@legal.terms.publish.intro">En ajoutant un dépôt au catalogue, vous garantissez :</p>
      <ul>
        <li i18n="@@legal.terms.publish.right">avoir le droit de publier son contenu sous la licence indiquée dans son manifeste ;</li>
        <li i18n="@@legal.terms.publish.noInfringement">que ce contenu ne porte atteinte aux droits de personne (droit d'auteur, marques, brevets, dessins et modèles) ;</li>
        <li i18n="@@legal.terms.publish.lawful">qu'il est licite et ne contient pas de données personnelles de tiers.</li>
      </ul>
      <p i18n="@@legal.terms.publish.forbiddenIntro">Sont notamment interdits :</p>
      <ul>
        <li i18n="@@legal.terms.publish.weapons">les armes, leurs pièces essentielles et leurs accessoires réglementés ;</li>
        <li i18n="@@legal.terms.publish.counterfeits">les contrefaçons et les copies de pièces protégées sans autorisation ;</li>
        <li i18n="@@legal.terms.publish.illegal">tout contenu illicite, haineux ou destiné à nuire ;</li>
        <li i18n="@@legal.terms.publish.disruptive">tout fichier conçu pour perturber la plateforme.</li>
      </ul>
      <p i18n="@@legal.terms.publish.repository">
        Le dépôt reste sous votre contrôle, sur la forge de votre choix. OpenParts en garde une copie
        de chaque version publiée, pour que les fichiers restent disponibles et vérifiables.
      </p>

      <h2 i18n="@@legal.terms.asIs.heading">Fichiers fournis en l'état</h2>
      <p i18n="@@legal.terms.asIs.body">
        Les fichiers et estimations (dimensions, temps, filament) sont produits automatiquement. Ils
        sont fournis sans garantie d'exactitude ni d'aptitude à un usage. Les pièces ne sont pas
        certifiées : ne les utilisez pas là où une défaillance mettrait en danger des personnes
        (sécurité, alimentation, médical, véhicules, charges suspendues) sans vérification par vos
        soins. Vous imprimez et utilisez les pièces sous votre responsabilité.
      </p>

      <h2 i18n="@@legal.terms.takedown.heading">Signalement et retrait</h2>
      <p i18n="@@legal.terms.takedown.body">
        Pour signaler un contenu, écrivez à <op-legal-contact /> avec l'adresse de la fiche, le
        motif, et vos coordonnées. Après examen, l'éditeur peut retirer une pièce du catalogue ; son
        auteur est informé lorsque c'est possible. L'auteur d'une pièce peut aussi la retirer
        lui-même depuis sa fiche, une fois connecté.
      </p>

      <h2 i18n="@@legal.terms.accounts.heading">Comptes</h2>
      <p i18n="@@legal.terms.accounts.body">
        La connexion passe par une forge. Un compte peut être suspendu en cas d'abus ou de non-respect
        de ces conditions. Voir la <a routerLink="/confidentialite">politique de confidentialité</a>.
      </p>

      <h2 i18n="@@legal.terms.liability.heading">Responsabilité et droit applicable</h2>
      <p i18n="@@legal.terms.liability.body">
        Le service est fourni gratuitement et sans garantie de disponibilité. L'éditeur ne répond que
        des dommages résultant de sa faute. Ces conditions peuvent évoluer ; la date de mise à jour
        figure en tête de page. Elles sont soumises au droit français.
      </p>
    </article>
  `,
})
export class TermsPage {
  protected readonly updated = LEGAL_UPDATED;
  /** Hors du français, les textes légaux sont une traduction : la version française fait foi. */
  protected readonly translated = languageOf(inject(LOCALE_ID)) !== DEFAULT_LANGUAGE;

  constructor() {
    inject(Seo).set({
      title: $localize`:@@legal.terms.seo.title:Conditions d'utilisation`,
      description: $localize`:@@legal.terms.seo.description:Règles de publication, retrait des contenus et responsabilités sur OpenParts.`,
      path: '/conditions',
    });
  }
}
