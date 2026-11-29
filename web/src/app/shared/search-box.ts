import { ChangeDetectionStrategy, Component, inject, input } from '@angular/core';
import { Router } from '@angular/router';

import { Icon } from './icon';

/**
 * Champ de recherche. Sans JavaScript, le formulaire s'envoie normalement
 * (GET /recherche?q=…) ; avec, la navigation reste dans l'application.
 */
@Component({
  selector: 'op-search-box',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './search-box.scss',
  template: `
    <form
      class="search"
      [class.search--large]="size() === 'large'"
      role="search"
      action="/recherche"
      method="get"
      (submit)="submit($event, field.value)"
    >
      <label class="visually-hidden" [for]="inputId()" i18n="@@searchbox.label">Rechercher une pièce</label>
      <op-icon class="search__icon" name="search" />
      <input
        #field
        class="search__input"
        type="search"
        name="q"
        [id]="inputId()"
        [value]="value()"
        [placeholder]="placeholder()"
        autocomplete="off"
        enterkeyhint="search"
        maxlength="200"
      />
      <button class="search__submit button button--primary" type="submit">
        <span class="search__label" [class.visually-hidden]="size() === 'compact'" i18n="@@searchbox.submit">Rechercher</span>
        <op-icon class="search__submit-icon" [class.search__submit-icon--always]="size() === 'compact'" name="search" />
      </button>
    </form>
  `,
})
export class SearchBox {
  readonly value = input('');
  readonly size = input<'large' | 'compact'>('large');
  readonly inputId = input('recherche');
  readonly placeholder = input($localize`:@@searchbox.placeholder:Crochet, boîte, PETG…`);

  private readonly router = inject(Router);

  submit(event: Event, query: string): void {
    event.preventDefault();
    const q = query.trim();
    void this.router.navigate(['/recherche'], { queryParams: q ? { q } : {} });
  }
}
