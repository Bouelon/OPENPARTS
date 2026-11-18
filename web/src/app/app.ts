import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter, map } from 'rxjs';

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
  private readonly router = inject(Router);

  /** La recherche compacte de l'en-tête est masquée là où une grande recherche est déjà présente. */
  protected readonly showHeaderSearch = toSignal(
    this.router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      map(() => !/^\/(recherche)?(\?|$)/.test(this.router.url)),
    ),
    { initialValue: false },
  );
}
