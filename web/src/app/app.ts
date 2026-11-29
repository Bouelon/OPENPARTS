import { ChangeDetectionStrategy, Component, LOCALE_ID, afterNextRender, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter, map } from 'rxjs';

import { LANGUAGES, Language, languageOf, localizedPath } from './core/i18n';
import { Session } from './core/session';
import { SITE_CONFIG } from './core/site-config';
import { Icon } from './shared/icon';
import { SearchBox } from './shared/search-box';

@Component({
  selector: 'op-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, Icon, SearchBox],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {
  protected readonly config = inject(SITE_CONFIG);
  protected readonly session = inject(Session);
  private readonly router = inject(Router);

  /** Langue de ce build, et les autres langues proposées par le sélecteur. */
  protected readonly language = languageOf(inject(LOCALE_ID));
  protected readonly otherLanguages = LANGUAGES.filter((language) => language !== this.language);

  /** Chemin de la page affichée (sans préfixe de langue), pour le sélecteur de langue. */
  private readonly path = toSignal(
    this.router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      map(() => this.router.url),
    ),
    { initialValue: '/' },
  );

  /** Page actuelle : destination après connexion. */
  protected readonly currentUrl = toSignal(
    this.router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      map(() => (this.router.url.startsWith('/connexion') ? '/' : this.router.url)),
    ),
    { initialValue: '/' },
  );

  /** La recherche compacte de l'en-tête est masquée là où une grande recherche est déjà présente. */
  protected readonly showHeaderSearch = toSignal(
    this.router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      map(() => !/^\/(recherche)?(\?|$)/.test(this.router.url)),
    ),
    { initialValue: false },
  );

  constructor() {
    afterNextRender(() => this.session.start());
  }

  /** Même page dans une autre langue (lien ordinaire : chaque langue est un autre build). */
  protected hrefIn(language: Language): string {
    return localizedPath(this.path(), language);
  }

  protected logout(): void {
    this.session.logout().subscribe({ error: () => this.session.account.set(null) });
  }
}
