import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { map } from 'rxjs';

import { Seo } from '../../core/seo';
import { Session } from '../../core/session';
import { safeReturn } from '../../core/return-path';

/** Connexion : un bouton par forge configurée. */
@Component({
  selector: 'op-login',
  imports: [RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    .login {
      display: grid;
      gap: var(--space-4);
      max-width: 36rem;
      padding-block: var(--space-7);
    }
    .login__providers {
      display: grid;
      gap: var(--space-2);
      margin: 0;
      padding: 0;
      list-style: none;
    }
    .login__providers .button {
      width: 100%;
      justify-content: flex-start;
    }
    .login__host {
      margin-left: auto;
      color: var(--text-muted);
      font-weight: 400;
    }
  `,
  template: `
    <div class="page login">
      <h1 i18n="@@login.title">Se connecter</h1>
      <p class="muted" i18n="@@login.intro">
        Connectez-vous avec votre compte de forge. OpenParts ne lit que votre profil public, et
        vérifie vos droits sur un dépôt seulement quand vous le demandez. Aucun mot de passe ni
        jeton n'est conservé.
      </p>
      @if (!session.known()) {
        <p class="muted" role="status" i18n="@@login.loading">Chargement…</p>
      } @else if (session.account(); as account) {
        <p role="status" i18n="@@login.connectedAs">Vous êtes connecté en tant que <strong>{{ account.login }}</strong> ({{ account.provider }}).</p>
        <p><a [routerLink]="back()" i18n="@@login.continue">Continuer</a></p>
      } @else if (session.enabled() && session.providers().length) {
        <ul class="login__providers">
          @for (provider of session.providers(); track provider.id) {
            <li>
              <a class="button" [href]="session.loginUrl(provider.id, back())">
                <ng-container i18n="@@login.continueWith">Continuer avec {{ provider.name }}</ng-container>
                <span class="login__host">{{ provider.host }}</span>
              </a>
            </li>
          }
        </ul>
        <p class="muted small" i18n="@@login.otherForge">
          Votre forge n'est pas dans la liste ? Vous pouvez quand même publier vos pièces : la
          connexion ne sert qu'à les gérer.
        </p>
      } @else {
        <p class="notice" role="status" i18n="@@login.disabled">La connexion n'est pas activée sur cette instance d'OpenParts.</p>
      }
    </div>
  `,
})
export class LoginPage {
  protected readonly session = inject(Session);
  private readonly route = inject(ActivatedRoute);

  private readonly retour = toSignal(
    this.route.queryParamMap.pipe(map((params) => params.get('retour'))),
    { initialValue: null },
  );
  protected readonly back = computed(() => safeReturn(this.retour()));

  constructor() {
    this.session.start();
    inject(Seo).set({
      title: $localize`:@@login.seo.title:Se connecter`,
      description: $localize`:@@login.seo.description:Connexion à OpenParts avec un compte de forge.`,
      path: '/connexion',
      noindex: true,
    });
  }
}
