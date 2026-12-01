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
        <a href="#pourquoi" i18n="@@guide.toc.why">Pourquoi OpenParts</a>
        <a href="#principe" i18n="@@guide.toc.principle">Le principe</a>
        <a href="#fiche" i18n="@@guide.toc.page">Sur la fiche d'une pièce</a>
        <a href="#origine" i18n="@@guide.toc.origin">D'où viennent les pièces</a>
        <a href="#participer" i18n="@@guide.toc.contribute">Participer</a>
      </nav>

      <section aria-labelledby="pourquoi">
        <h2 id="pourquoi" i18n="@@guide.why.heading">Pourquoi OpenParts</h2>

        <h3 i18n="@@guide.why.problem.heading">Le problème</h3>
        <p i18n="@@guide.why.problem.files">
          Les bibliothèques de modèles 3D en ligne partagent surtout des fichiers figés : un STL,
          aux dimensions choisies par son auteur. Il faut un support pour une étagère de 18 mm au
          lieu de 20, une boîte un peu plus haute, un adaptateur pour un autre diamètre de tuyau ?
          On cherche une variante, ou on redessine la pièce.
        </p>
        <p i18n="@@guide.why.problem.trust">
          On ne sait pas non plus, avant d'imprimer, si un fichier est sain : maillage troué, pièce
          trop grande pour le plateau, temps d'impression inconnu. Et ces fichiers vivent sur des
          plateformes privées, sous leurs conditions : un compte supprimé, un changement de
          politique ou une fermeture, et des milliers de pièces disparaissent.
        </p>

        <h3 i18n="@@guide.why.solution.heading">Ce que propose OpenParts</h3>
        <ul>
          <li i18n="@@guide.why.solution.source">
            <strong>La source plutôt que le fichier.</strong> Chaque pièce est un programme
            OpenSCAD dont les mesures sont des paramètres : vous les réglez, le site construit la
            pièce qui vous convient.
          </li>
          <li i18n="@@guide.why.solution.checked">
            <strong>Des pièces vérifiées.</strong> Chaque version est construite dans un bac à
            sable puis tranchée avec un vrai logiciel : vous voyez ses dimensions, son temps
            d'impression et son filament avant de lancer quoi que ce soit.
          </li>
          <li i18n="@@guide.why.solution.durable">
            <strong>Des pièces qui durent.</strong> La pièce reste dans le dépôt de son auteur, sur
            la forge de son choix ; chaque version est un tag qui ne change plus, et sa source est
            archivée ici.
          </li>
          <li i18n="@@guide.why.solution.free">
            <strong>Ouvert de bout en bout.</strong> Chaque licence permet de modifier et de partager
            la pièce ; logiciel du site libre (AGPL-3.0), ni publicité ni traceur, aucun compte pour
            télécharger.
          </li>
        </ul>

        <h3 i18n="@@guide.why.compare.heading">Ce qui change par rapport aux autres bibliothèques</h3>
        <p i18n="@@guide.why.compare.intro">
          Thingiverse, Printables, MakerWorld, Cults3D ou MyMiniFactory rassemblent des millions de
          modèles et de vraies communautés ; OpenParts ne les remplace pas. Il fait un autre choix,
          réservé aux pièces décrites par leur code :
        </p>
        <div class="guide__table" tabindex="0" role="region" aria-label="Tableau de comparaison" i18n-aria-label="@@guide.why.compare.region">
          <table>
            <caption class="visually-hidden" i18n="@@guide.why.compare.caption">Comparaison entre les bibliothèques de modèles habituelles et OpenParts</caption>
            <thead>
              <tr>
                <th scope="col"><span class="visually-hidden" i18n="@@guide.why.compare.aspect">Aspect</span></th>
                <th scope="col" i18n="@@guide.why.compare.others">Bibliothèques habituelles</th>
                <th scope="col">OpenParts</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row" i18n="@@guide.why.compare.shared.label">Ce qui est partagé</th>
                <td i18n="@@guide.why.compare.shared.others">surtout des fichiers STL ou 3MF, aux dimensions fixes</td>
                <td i18n="@@guide.why.compare.shared.us">le code source OpenSCAD, toujours paramétrable</td>
              </tr>
              <tr>
                <th scope="row" i18n="@@guide.why.compare.custom.label">Personnalisation</th>
                <td i18n="@@guide.why.compare.custom.others">pour certains modèles seulement, quand l'auteur l'a prévue</td>
                <td i18n="@@guide.why.compare.custom.us">pour chaque pièce, dans le navigateur</td>
              </tr>
              <tr>
                <th scope="row" i18n="@@guide.why.compare.check.label">Vérification</th>
                <td i18n="@@guide.why.compare.check.others">commentaires et photos d'impression des membres</td>
                <td i18n="@@guide.why.compare.check.us">construction et tranchage automatiques de chaque version</td>
              </tr>
              <tr>
                <th scope="row" i18n="@@guide.why.compare.versions.label">Versions</th>
                <td i18n="@@guide.why.compare.versions.others">un fichier remplace le précédent</td>
                <td i18n="@@guide.why.compare.versions.us">tags git immuables, source de chaque version archivée</td>
              </tr>
              <tr>
                <th scope="row" i18n="@@guide.why.compare.home.label">Où vit la pièce</th>
                <td i18n="@@guide.why.compare.home.others">sur les serveurs de la plateforme, sous ses conditions</td>
                <td i18n="@@guide.why.compare.home.us">dans le dépôt git de l'auteur, sur la forge de son choix</td>
              </tr>
              <tr>
                <th scope="row" i18n="@@guide.why.compare.license.label">Licences</th>
                <td i18n="@@guide.why.compare.license.others">libres, restrictives ou payantes</td>
                <td i18n="@@guide.why.compare.license.us">modification et partage toujours permis ; usage non commercial signalé</td>
              </tr>
              <tr>
                <th scope="row" i18n="@@guide.why.compare.platform.label">Plateforme</th>
                <td i18n="@@guide.why.compare.platform.others">logiciel privé, souvent lié à un fabricant d'imprimantes ou à une boutique</td>
                <td i18n="@@guide.why.compare.platform.us">logiciel libre, sans publicité ni traceur</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="muted" i18n="@@guide.why.compare.limits">
          En contrepartie, le catalogue est plus petit et ne contient que des pièces conçues avec
          OpenSCAD : des objets techniques et utilitaires plutôt que des figurines ou des
          sculptures.
        </p>

        <h3 i18n="@@guide.why.join.heading">Pourquoi participer</h3>
        <ul>
          <li i18n="@@guide.why.join.authors">
            <strong>Si vous concevez des pièces</strong> : publiée ici, votre pièce sert à tous ceux
            qui ont besoin d'une autre taille, sans que vous ayez à préparer chaque variante. Elle
            reste dans votre dépôt, sous votre licence et votre nom.
          </li>
          <li i18n="@@guide.why.join.makers">
            <strong>Si vous imprimez</strong> : chaque pièce que vous signalez, corrigez ou faites
            connaître aide la prochaine personne qui cherche exactement cette mesure.
          </li>
          <li i18n="@@guide.why.join.commons">
            <strong>Pour tous</strong> : des pièces utiles, réparables et adaptables, qui
            appartiennent à tout le monde et ne dépendent d'aucune entreprise.
          </li>
        </ul>
      </section>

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
            la <strong>licence</strong> : toutes permettent de modifier et de partager la pièce. La
            fiche précise si un usage commercial est permis.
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
