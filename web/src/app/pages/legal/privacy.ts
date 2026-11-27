import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Seo } from '../../core/seo';
import { LEGAL_UPDATED, LegalContact } from './contact';

@Component({
  selector: 'op-privacy',
  imports: [RouterLink, LegalContact],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './legal.scss',
  template: `
    <article class="page legal">
      <h1>Politique de confidentialité</h1>
      <p class="legal__updated">Mise à jour le {{ updated }}.</p>
      <p>
        OpenParts collecte le moins de données possible : pas de publicité, pas de mesure
        d'audience, pas de traceur ni de ressource tierce chargée par vos pages. Le responsable du
        traitement est l'éditeur du site (voir les <a routerLink="/mentions-legales">mentions
        légales</a>), joignable à <op-legal-contact />.
      </p>

      <h2>Si vous consultez le site</h2>
      <p>Aucun compte n'est nécessaire. Seule votre adresse IP est utilisée :</p>
      <ul>
        <li>
          pour limiter le nombre de requêtes par visiteur et protéger le service : elle sert de clé
          à un compteur effacé automatiquement en moins d'une heure ;
        </li>
        <li>
          dans les journaux techniques du serveur d'entrée, pour la sécurité et le diagnostic : ces
          journaux sont de taille limitée et remplacés automatiquement au fil du temps.
        </li>
      </ul>
      <p>Base légale : l'intérêt légitime de l'éditeur à assurer la sécurité du service.</p>

      <h2>Si vous vous connectez</h2>
      <p>
        La connexion passe par une forge (Codeberg, GitHub, GitLab…) : OpenParts ne connaît pas votre
        mot de passe. La forge nous transmet votre identifiant, votre nom public, l'adresse de votre
        avatar et de votre profil, que nous conservons avec la date de création du compte et de la
        dernière connexion. Le jeton d'accès de la forge n'est pas conservé.
      </p>
      <p>
        Une session dure 30 jours au plus ; seule une empreinte de son jeton est stockée. Votre
        avatar est affiché depuis le serveur de la forge, qui voit alors votre adresse IP.
      </p>
      <p>
        Base légale : l'exécution du service que vous demandez (gérer vos pièces). Ces données sont
        conservées tant que le compte existe ; écrivez à <op-legal-contact /> pour le supprimer.
      </p>

      <h2>Cookies</h2>
      <p>Le site n'utilise que des cookies techniques, indispensables et sans consentement préalable :</p>
      <dl>
        <dt><code>op_session</code></dt>
        <dd>votre session de connexion, 30 jours au plus ;</dd>
        <dt><code>XSRF-TOKEN</code></dt>
        <dd>protection contre les requêtes forgées, même durée ;</dd>
        <dt><code>op_oauth</code></dt>
        <dd>le temps de la connexion à la forge, puis effacé.</dd>
      </dl>
      <p>Sans connexion, aucun cookie n'est déposé.</p>

      <h2>Destinataires et hébergement</h2>
      <p>
        Les données ne sont ni vendues ni transmises à des tiers. Elles sont hébergées par
        l'hébergeur indiqué dans les mentions légales, et sauvegardées chaque nuit sur un serveur de
        l'éditeur ; les sauvegardes sont conservées 12 mois au plus.
      </p>

      <h2>Vos droits</h2>
      <p>
        Vous pouvez demander l'accès à vos données, leur rectification, leur effacement, leur
        portabilité, ou vous opposer à leur traitement ou en demander la limitation, en écrivant à
        <op-legal-contact />. Si vous estimez que vos droits ne sont pas respectés, vous pouvez
        adresser une réclamation à la CNIL
        (<a href="https://www.cnil.fr/fr/plaintes" rel="noopener">cnil.fr</a>).
      </p>
    </article>
  `,
})
export class PrivacyPage {
  protected readonly updated = LEGAL_UPDATED;

  constructor() {
    inject(Seo).set({
      title: 'Politique de confidentialité',
      description: 'Données personnelles et cookies sur OpenParts.',
      path: '/confidentialite',
    });
  }
}
