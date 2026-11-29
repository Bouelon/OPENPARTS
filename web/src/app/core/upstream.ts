import type { UpstreamState } from '../api/generated';

export interface UpstreamBadge {
  readonly label: string;
  /** Explication complète, lue après l'étiquette par les lecteurs d'écran. */
  readonly detail: string;
}

/**
 * État du tag d'une version dans le dépôt d'origine. Rien à signaler tant que le
 * tag est présent : la version publiée et sa source archivée ne changent jamais.
 */
export function upstreamBadge(state: UpstreamState): UpstreamBadge | null {
  switch (state) {
    case 'moved':
      return {
        label: $localize`:@@upstream.moved.label:Tag déplacé`,
        detail: $localize`:@@upstream.moved.detail:le tag désigne désormais un autre commit ; la version publiée reste celle d’origine`,
      };
    case 'removed':
      return {
        label: $localize`:@@upstream.removed.label:Tag supprimé`,
        detail: $localize`:@@upstream.removed.detail:le tag n’existe plus dans le dépôt ; OpenParts en conserve la source`,
      };
    default:
      return null;
  }
}
