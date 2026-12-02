import { ChangeDetectionStrategy, Component, LOCALE_ID, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Seo } from '../../core/seo';
import { DEFAULT_LANGUAGE, languageOf } from '../../core/i18n';
import { LEGAL_UPDATED, LegalContact } from './contact';

@Component({
  selector: 'op-privacy',
  imports: [RouterLink, LegalContact],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './legal.scss',
  template: `
    <article class="page legal">
      <h1 i18n="@@legal.privacy.title">Politique de confidentialité</h1>
      <p class="legal__updated" i18n="@@legal.privacy.updated">Mise à jour le {{ updated }}.</p>
      @if (translated) {
        <p class="legal__updated" i18n="@@legal.translationNote">Cette page est une traduction fournie pour information ; la version française fait foi.</p>
      }
      <p i18n="@@legal.privacy.intro">
        OpenParts collecte le moins de données possible : pas de publicité, pas de mesure
        d'audience, pas de traceur ni de ressource tierce chargée par vos pages. Le responsable du
        traitement est l'éditeur du site (voir les <a routerLink="/mentions-legales">mentions
        légales</a>), joignable à <op-legal-contact />.
      </p>

      <h2 i18n="@@legal.privacy.visit.heading">Si vous consultez le site</h2>
      <p i18n="@@legal.privacy.visit.ipOnly">Aucun compte n'est nécessaire. Seule votre adresse IP est utilisée :</p>
      <ul>
        <li i18n="@@legal.privacy.visit.rateLimit">
          pour limiter le nombre de requêtes par visiteur et protéger le service : elle sert de clé
          à un compteur effacé automatiquement en moins d'une heure ;
        </li>
        <li i18n="@@legal.privacy.visit.logs">
          dans les journaux techniques du serveur d'entrée, pour la sécurité et le diagnostic : ces
          journaux sont de taille limitée et remplacés automatiquement au fil du temps.
        </li>
        <li i18n="@@legal.privacy.visit.stats">
          pour mesurer la fréquentation du site (pages vues, nombre de visiteurs) : chaque nuit, les
          visites de la veille sont recopiées avec une adresse tronquée (dernier nombre effacé), qui
          ne permet plus de vous identifier, et conservées 13 mois au plus. Aucun cookie, aucun
          service tiers.
        </li>
      </ul>
      <p i18n="@@legal.privacy.visit.clicks">
        Les clics sur « Télécharger » et « Ouvrir dans le trancheur » sont comptés : seul un total
        par fichier et par jour est enregistré, sans adresse IP ni rien qui vous identifie.
      </p>
      <p i18n="@@legal.privacy.visit.searches">
        Les textes tapés dans la recherche sont comptés de la même façon (texte, nombre de fois par
        jour, nombre de résultats), pour savoir quelles pièces manquent au catalogue ; ils sont
        effacés au bout de 13 mois. N'y tapez pas d'informations personnelles.
      </p>
      <p i18n="@@legal.privacy.visit.legalBasis">Base légale : l'intérêt légitime de l'éditeur à assurer la sécurité du service.</p>

      <h2 i18n="@@legal.privacy.login.heading">Si vous vous connectez</h2>
      <p i18n="@@legal.privacy.login.forge">
        La connexion passe par une forge (Codeberg, GitHub, GitLab…) : OpenParts ne connaît pas votre
        mot de passe. La forge nous transmet votre identifiant, votre nom public, l'adresse de votre
        avatar et de votre profil, que nous conservons avec la date de création du compte et de la
        dernière connexion. Le jeton d'accès de la forge n'est pas conservé.
      </p>
      <p i18n="@@legal.privacy.login.session">
        Une session dure 30 jours au plus ; seule une empreinte de son jeton est stockée. Votre
        avatar est affiché depuis le serveur de la forge, qui voit alors votre adresse IP.
      </p>
      <p i18n="@@legal.privacy.login.legalBasis">
        Base légale : l'exécution du service que vous demandez (gérer vos pièces). Ces données sont
        conservées tant que le compte existe ; écrivez à <op-legal-contact /> pour le supprimer.
      </p>

      <h2 i18n="@@legal.privacy.cookies.heading">Cookies</h2>
      <p i18n="@@legal.privacy.cookies.intro">Le site n'utilise que des cookies techniques, indispensables et sans consentement préalable :</p>
      <dl>
        <dt><code>op_session</code></dt>
        <dd i18n="@@legal.privacy.cookies.session">votre session de connexion, 30 jours au plus ;</dd>
        <dt><code>XSRF-TOKEN</code></dt>
        <dd i18n="@@legal.privacy.cookies.xsrf">protection contre les requêtes forgées, même durée ;</dd>
        <dt><code>op_oauth</code></dt>
        <dd i18n="@@legal.privacy.cookies.oauth">le temps de la connexion à la forge, puis effacé.</dd>
      </dl>
      <p i18n="@@legal.privacy.cookies.none">Sans connexion, aucun cookie n'est déposé.</p>

      <h2 i18n="@@legal.privacy.recipients.heading">Destinataires et hébergement</h2>
      <p i18n="@@legal.privacy.recipients.body">
        Les données ne sont ni vendues ni transmises à des tiers. Elles sont hébergées par
        l'hébergeur indiqué dans les mentions légales, et sauvegardées chaque nuit sur un serveur de
        l'éditeur ; les sauvegardes sont conservées 12 mois au plus.
      </p>

      <h2 i18n="@@legal.privacy.rights.heading">Vos droits</h2>
      <p i18n="@@legal.privacy.rights.body">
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
  /** Hors du français, les textes légaux sont une traduction : la version française fait foi. */
  protected readonly translated = languageOf(inject(LOCALE_ID)) !== DEFAULT_LANGUAGE;

  constructor() {
    inject(Seo).set({
      title: $localize`:@@legal.privacy.seo.title:Politique de confidentialité`,
      description: $localize`:@@legal.privacy.seo.description:Données personnelles et cookies sur OpenParts.`,
      path: '/confidentialite',
    });
  }
}
