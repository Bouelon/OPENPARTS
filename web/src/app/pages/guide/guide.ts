import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Seo } from '../../core/seo';
import { SITE_CONFIG } from '../../core/site-config';
import { SLICERS } from '../../core/slicers';
import { LegalContact } from '../legal/contact';

/** Exemple de manifeste : clés et syntaxe du format piece.yaml (non traduit). */
const MANIFEST = `name: Cale de porte
version: 1.0.0
license: CC-BY-SA-4.0
description: Une cale de porte simple, imprimable sans support.
entrypoint: src/piece.scad
authors:
  - Camille Martin <camille@example.org>
parameters:
  - name: hauteur
    type: number
    default: 20
    min: 5
    max: 60
    description: Hauteur de la cale, en mm.`;

/** Page « Comment ça marche » : fonctionnement du catalogue et façons d'y participer. */
@Component({
  selector: 'op-guide',
  imports: [RouterLink, LegalContact],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './guide.scss',
  template: `
    <article class="page guide">
      <h1 i18n="@@guide.title">Comment ça marche</h1>
      <p class="guide__lead" i18n="@@guide.lead">
        OpenParts est un catalogue libre de pièces imprimables en 3D. Chaque pièce est décrite par
        son code source OpenSCAD : vous pouvez l'adapter à vos mesures, puis télécharger un fichier
        prêt à imprimer, construit et vérifié par le site.
      </p>
      <nav class="guide__toc" aria-label="Sommaire" i18n-aria-label="@@guide.toc.label">
        <a href="#principe" i18n="@@guide.toc.principle">Le principe</a>
        <a href="#fiche" i18n="@@guide.toc.page">Sur la fiche d'une pièce</a>
        <a href="#origine" i18n="@@guide.toc.origin">D'où viennent les pièces</a>
        <a href="#participer" i18n="@@guide.toc.contribute">Participer</a>
      </nav>

      <section aria-labelledby="principe">
        <h2 id="principe" i18n="@@guide.principle.heading">Le principe</h2>
        <ol class="guide__steps">
          <li i18n="@@guide.principle.repo">
            <strong>Une pièce est un dépôt git public</strong>, sur n'importe quelle forge (GitHub,
            GitLab, Codeberg, Forgejo, Gitea…). Il contient un fichier OpenSCAD et un manifeste
            <code>piece.yaml</code> : nom, licence, auteurs et paramètres modifiables.
          </li>
          <li i18n="@@guide.principle.version">
            <strong>Chaque tag de version devient une version</strong> de la pièce (par exemple
            <code>v1.0.0</code>). Sa source est archivée : la pièce reste disponible même si le
            dépôt disparaît.
          </li>
          <li i18n="@@guide.principle.build">
            <strong>Le site construit la pièce</strong> dans un bac à sable isolé, sans accès au
            réseau : fichiers STL et 3MF, et une vignette.
          </li>
          <li i18n="@@guide.principle.validation">
            <strong>Puis il la vérifie</strong> : maillage étanche, dimensions, et un vrai tranchage
            avec PrusaSlicer, qui donne le temps d'impression et la quantité de filament. Une pièce
            qui passe ces contrôles reçoit le badge « Validée ».
          </li>
        </ol>
      </section>

      <section aria-labelledby="fiche">
        <h2 id="fiche" i18n="@@guide.page.heading">Sur la fiche d'une pièce</h2>
        <ul>
          <li i18n="@@guide.page.viewer">une <strong>visionneuse 3D</strong> pour regarder la pièce sous tous les angles ;</li>
          <li i18n="@@guide.page.customize">
            <strong>Personnaliser</strong> : changez les paramètres (longueur, diamètre, texte…), le
            site construit votre version sur mesure en quelques dizaines de secondes ;
          </li>
          <li i18n="@@guide.page.download">le <strong>téléchargement</strong> des fichiers STL et 3MF, et de la source de chaque version ;</li>
          <li i18n="@@guide.page.slicer">
            <strong>Ouvrir dans le trancheur</strong> : le fichier s'ouvre directement dans
            {{ slicers }}, s'il est installé sur votre ordinateur (certains demandent
            une confirmation) ;
          </li>
          <li i18n="@@guide.page.related">
            les <strong>dérivées</strong> (pièces qui partent de celle-ci) et les
            <strong>pièces semblables</strong>, repérées d'après leur forme ;
          </li>
          <li i18n="@@guide.page.license">
            la <strong>licence</strong> : toutes les pièces sont sous licence libre. La fiche précise
            si un usage commercial est permis.
          </li>
        </ul>
      </section>

      <section aria-labelledby="origine">
        <h2 id="origine" i18n="@@guide.origin.heading">D'où viennent les pièces</h2>
        <p i18n="@@guide.origin.authors">
          Une partie des pièces est publiée directement par leurs auteurs. Les autres sont des
          créations OpenSCAD que leurs auteurs ont partagées sous licence libre sur d'autres sites :
          nous en faisons une copie sans modifier leur code, avec leur licence et un lien vers le
          dépôt d'origine, et l'auteur est nommé sur la fiche.
        </p>
        <p i18n="@@guide.origin.removal">
          Nous prévenons chaque auteur. S'il préfère ne pas figurer au catalogue, sa pièce est
          retirée, sans discussion : écrivez à <op-legal-contact />.
        </p>
      </section>

      <section aria-labelledby="participer">
        <h2 id="participer" i18n="@@guide.contribute.heading">Participer</h2>

        <h3 i18n="@@guide.publish.heading">Publier votre pièce</h3>
        <ol class="guide__steps">
          <li i18n="@@guide.publish.repo">
            Créez un dépôt git public, sur la forge de votre choix, joignable en https.
          </li>
          <li i18n="@@guide.publish.scad">
            Ajoutez votre fichier OpenSCAD, par exemple <code>src/piece.scad</code>. Les paramètres
            modifiables sont ses variables de premier niveau.
          </li>
          <li>
            <span i18n="@@guide.publish.manifest">Ajoutez un fichier <code>piece.yaml</code> à la racine du dépôt :</span>
            <pre class="guide__code"><code>{{ manifest }}</code></pre>
          </li>
          <li i18n="@@guide.publish.tag">
            Publiez une version avec un tag git identique au champ <code>version</code>
            (<code>v1.0.0</code> ou <code>1.0.0</code>).
          </li>
          <li>
            <span i18n="@@guide.publish.submit">Ajoutez la pièce au catalogue, en donnant l'adresse du dépôt à l'API :</span>
            <pre class="guide__code"><code>{{ submit }}</code></pre>
            <span i18n="@@guide.publish.after">
              Elle apparaît dans le catalogue quelques minutes plus tard, une fois construite. Si le
              manifeste contient une erreur, la réponse l'explique. Détail de l'API :
              <a href="/api/docs">documentation</a>.
            </span>
          </li>
        </ol>
        <p i18n="@@guide.publish.updates">
          Pour corriger ou améliorer la pièce, publiez un nouveau tag : les versions déjà publiées
          ne changent jamais. Le site relit les dépôts toutes les 6 heures ; pour qu'un nouveau tag
          soit pris en compte aussitôt, ajoutez le webhook indiqué sur la fiche, dans la rubrique
          « Vous êtes l’auteur ? Gérez cette pièce ». Pour une pièce dérivée d'une autre, indiquez le dépôt d'origine
          dans le manifeste (<code>forked_from</code>) : les deux fiches seront reliées.
        </p>

        <h3 i18n="@@guide.claim.heading">Vous êtes l'auteur d'une pièce du catalogue ?</h3>
        <p i18n="@@guide.claim.body">
          <a routerLink="/connexion">Connectez-vous</a> avec votre compte de forge, puis prouvez
          depuis la fiche, rubrique « Vous êtes l’auteur ? Gérez cette pièce », que vous gérez le dépôt. Vous pourrez
          alors le faire relire à la demande, retirer la pièce ou la republier. Si votre forge n'est
          pas proposée à la connexion, écrivez-nous : nous vous confierons la pièce.
        </p>

        <h3 i18n="@@guide.help.heading">Autres façons d'aider</h3>
        <ul>
          <li i18n="@@guide.help.report">
            signalez une pièce qui s'imprime mal, une erreur de crédit ou de licence, ou proposez
            une pièce libre qui mériterait d'être au catalogue, en écrivant à
            <op-legal-contact /> ;
          </li>
          <li i18n="@@guide.help.share">imprimez, partagez les fiches qui vous ont servi, et parlez du catalogue autour de vous.</li>
        </ul>
      </section>
    </article>
  `,
})
export class GuidePage {
  private readonly config = inject(SITE_CONFIG);
  protected readonly manifest = MANIFEST;
  protected readonly submit =
    `curl -X POST ${this.config.siteUrl}/api/pieces \\\n` +
    `     -H 'Content-Type: application/json' \\\n` +
    `     -d '{"repo_url": "https://github.com/vous/cale-de-porte"}'`;
  protected readonly slicers = SLICERS.map((slicer) => slicer.name).join(', ');

  constructor() {
    inject(Seo).set({
      title: $localize`:@@guide.seo.title:Comment ça marche`,
      description: $localize`:@@guide.seo.description:Comment OpenParts construit et vérifie les pièces, et comment publier la vôtre.`,
      path: '/comment-ca-marche',
    });
  }
}
