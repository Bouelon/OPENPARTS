import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Seo } from '../../core/seo';
import { LEGAL_UPDATED, LegalContact } from './contact';

@Component({
  selector: 'op-terms',
  imports: [RouterLink, LegalContact],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './legal.scss',
  template: `
    <article class="page legal">
      <h1>Conditions d'utilisation</h1>
      <p class="legal__updated">Mises à jour le {{ updated }}.</p>

      <h2>Le service</h2>
      <p>
        OpenParts est un catalogue gratuit de pièces imprimables en 3D. Chaque pièce vient d'un dépôt
        git public qui contient sa source OpenSCAD ; la plateforme la construit, la vérifie et
        propose les fichiers à imprimer. Utiliser le site vaut acceptation de ces conditions.
      </p>

      <h2>Publier une pièce</h2>
      <p>En ajoutant un dépôt au catalogue, vous garantissez :</p>
      <ul>
        <li>avoir le droit de publier son contenu sous la licence indiquée dans son manifeste ;</li>
        <li>que ce contenu ne porte atteinte aux droits de personne (droit d'auteur, marques, brevets, dessins et modèles) ;</li>
        <li>qu'il est licite et ne contient pas de données personnelles de tiers.</li>
      </ul>
      <p>Sont notamment interdits :</p>
      <ul>
        <li>les armes, leurs pièces essentielles et leurs accessoires réglementés ;</li>
        <li>les contrefaçons et les copies de pièces protégées sans autorisation ;</li>
        <li>tout contenu illicite, haineux ou destiné à nuire ;</li>
        <li>tout fichier conçu pour perturber la plateforme.</li>
      </ul>
      <p>
        Le dépôt reste sous votre contrôle, sur la forge de votre choix. OpenParts en garde une copie
        de chaque version publiée, pour que les fichiers restent disponibles et vérifiables.
      </p>

      <h2>Fichiers fournis en l'état</h2>
      <p>
        Les fichiers et estimations (dimensions, temps, filament) sont produits automatiquement. Ils
        sont fournis sans garantie d'exactitude ni d'aptitude à un usage. Les pièces ne sont pas
        certifiées : ne les utilisez pas là où une défaillance mettrait en danger des personnes
        (sécurité, alimentation, médical, véhicules, charges suspendues) sans vérification par vos
        soins. Vous imprimez et utilisez les pièces sous votre responsabilité.
      </p>

      <h2>Signalement et retrait</h2>
      <p>
        Pour signaler un contenu, écrivez à <op-legal-contact /> avec l'adresse de la fiche, le
        motif, et vos coordonnées. Après examen, l'éditeur peut retirer une pièce du catalogue ; son
        auteur est informé lorsque c'est possible. L'auteur d'une pièce peut aussi la retirer
        lui-même depuis sa fiche, une fois connecté.
      </p>

      <h2>Comptes</h2>
      <p>
        La connexion passe par une forge. Un compte peut être suspendu en cas d'abus ou de non-respect
        de ces conditions. Voir la <a routerLink="/confidentialite">politique de confidentialité</a>.
      </p>

      <h2>Responsabilité et droit applicable</h2>
      <p>
        Le service est fourni gratuitement et sans garantie de disponibilité. L'éditeur ne répond que
        des dommages résultant de sa faute. Ces conditions peuvent évoluer ; la date de mise à jour
        figure en tête de page. Elles sont soumises au droit français.
      </p>
    </article>
  `,
})
export class TermsPage {
  protected readonly updated = LEGAL_UPDATED;

  constructor() {
    inject(Seo).set({
      title: "Conditions d'utilisation",
      description: 'Règles de publication, retrait des contenus et responsabilités sur OpenParts.',
      path: '/conditions',
    });
  }
}
