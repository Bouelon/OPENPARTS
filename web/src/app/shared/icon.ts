import { ChangeDetectionStrategy, Component, input } from '@angular/core';

export type IconName =
  | 'search'
  | 'download'
  | 'external'
  | 'check'
  | 'alert'
  | 'clock'
  | 'spool'
  | 'ruler'
  | 'branch'
  | 'chevron'
  | 'cube'
  | 'close'
  | 'filter'
  | 'reset'
  | 'file'
  | 'code';

/** Icônes au trait (24 × 24, trait 1,75), dessinées pour OpenParts. Décoratives par défaut. */
@Component({
  selector: 'op-icon',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { class: 'op-icon', 'aria-hidden': 'true' },
  styles: `
    :host {
      display: inline-flex;
      flex: none;
    }
    svg {
      width: var(--icon-size, 1.125rem);
      height: var(--icon-size, 1.125rem);
    }
  `,
  template: `
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="1.75"
      stroke-linecap="round"
      stroke-linejoin="round"
      focusable="false"
    >
      @switch (name()) {
        @case ('search') {
          <circle cx="11" cy="11" r="7" />
          <path d="M20.5 20.5l-4.6-4.6" />
        }
        @case ('download') {
          <path d="M12 3.5v11.5M7 10.5l5 5 5-5M5 20.5h14" />
        }
        @case ('external') {
          <path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" />
        }
        @case ('check') {
          <path d="M20 6.5L9.5 17 4 11.5" />
        }
        @case ('alert') {
          <path d="M12 3.5l9 16H3z" />
          <path d="M12 10v4M12 17.25v.01" />
        }
        @case ('clock') {
          <circle cx="12" cy="12" r="8.5" />
          <path d="M12 7.5V12l3 2" />
        }
        @case ('spool') {
          <circle cx="12" cy="12" r="8.5" />
          <circle cx="12" cy="12" r="3" />
          <path d="M12 3.5v5.5" />
        }
        @case ('ruler') {
          <path d="M3.5 16.5L16.5 3.5l4 4-13 13z" />
          <path d="M7.5 12.5l2 2M10.5 9.5l2 2M13.5 6.5l2 2" />
        }
        @case ('branch') {
          <circle cx="6" cy="5.5" r="2" />
          <circle cx="6" cy="18.5" r="2" />
          <circle cx="18" cy="7" r="2" />
          <path d="M6 7.5v9M18 9c0 5.5-12 3-12 7.5" />
        }
        @case ('chevron') {
          <path d="M6 9.5l6 6 6-6" />
        }
        @case ('cube') {
          <path d="M12 2.5l8.5 4.75v9.5L12 21.5l-8.5-4.75v-9.5z" />
          <path d="M3.5 7.25L12 12l8.5-4.75M12 12v9.5" />
        }
        @case ('close') {
          <path d="M6 6l12 12M18 6L6 18" />
        }
        @case ('filter') {
          <path d="M3.5 5h17l-6.5 7.5v6l-4 2v-8z" />
        }
        @case ('reset') {
          <path d="M4 12a8 8 0 1 0 2.4-5.7" />
          <path d="M4 4.5v4.5h4.5" />
        }
        @case ('file') {
          <path d="M14 3.5H6.5a1 1 0 0 0-1 1v15a1 1 0 0 0 1 1h11a1 1 0 0 0 1-1V8z" />
          <path d="M14 3.5V8h4.5" />
        }
        @case ('code') {
          <path d="M8.5 7l-5 5 5 5M15.5 7l5 5-5 5" />
        }
      }
    </svg>
  `,
})
export class Icon {
  readonly name = input.required<IconName>();
}
