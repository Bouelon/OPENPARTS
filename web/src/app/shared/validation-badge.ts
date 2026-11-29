import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { Icon, type IconName } from './icon';

/** Verdict de la validation automatique d'une version. */
@Component({
  selector: 'op-validation-badge',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <span class="badge" [class]="'badge badge--' + view().tone">
      @if (view().icon; as icon) {
        <op-icon [name]="icon" style="--icon-size: 0.875rem" />
      }
      {{ view().label }}
    </span>
  `,
})
export class ValidationBadge {
  /** true : validée ; false : problèmes détectés ; null : pas encore validée. */
  readonly validated = input.required<boolean | null | undefined>();

  protected readonly view = computed((): { label: string; tone: string; icon: IconName | null } => {
    switch (this.validated()) {
      case true:
        return { label: $localize`:@@badge.validated:Validée`, tone: 'success', icon: 'check' };
      case false:
        return { label: $localize`:@@badge.toCheck:À vérifier`, tone: 'warning', icon: 'alert' };
      default:
        return { label: $localize`:@@badge.notValidated:Non validée`, tone: 'neutral', icon: null };
    }
  });
}
