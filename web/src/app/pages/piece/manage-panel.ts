import { DOCUMENT } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
} from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, NavigationEnd, Router, RouterLink } from '@angular/router';
import { type Observable, filter, map } from 'rxjs';

import type { ManageOut } from '../../api/generated';
import { ApiError } from '../../core/api';
import { formatDate } from '../../core/format';
import { Session } from '../../core/session';
import { Icon } from '../../shared/icon';

/** Messages affichés au retour de la forge (paramètres posés par l'API). */
export const RETURN_MESSAGES: Readonly<Record<string, string>> = {
  'gestion=ok': $localize`:@@manage.return.ok:C’est confirmé : vous gérez cette pièce.`,
  'gestion=refus': $localize`:@@manage.return.refused:La forge n’a pas confirmé vos droits d’administration sur ce dépôt. Vous pouvez aussi prouver la gestion par un tag.`,
  'gestion=autre-forge': $localize`:@@manage.return.other-forge:Ce dépôt n’est pas hébergé sur cette forge : utilisez la vérification par tag.`,
  'connexion=annulee': $localize`:@@manage.return.login-cancelled:Connexion annulée.`,
  'connexion=refusee': $localize`:@@manage.return.login-refused:La connexion n’a pas abouti. Réessayez.`,
  'connexion=erreur': $localize`:@@manage.return.login-error:La forge n’a pas répondu correctement. Réessayez dans un instant.`,
  'connexion=expiree': $localize`:@@manage.return.login-expired:La connexion a expiré. Réessayez.`,
};

/** Nombre de relectures attendues après le tag (une toutes les 3 s). */
const POLLS = 20;
const POLL_MS = 3000;

/**
 * Gestion d'une pièce par l'auteur : webhook, preuve de gestion (forge ou tag),
 * relecture, retrait et republication. Affiché uniquement dans le navigateur.
 */
@Component({
  selector: 'op-manage-panel',
  imports: [RouterLink, Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './manage-panel.scss',
  template: `
    <details class="manage" [open]="open()">
      <summary>{{ summaryText() }}</summary>

      @if (returnMessage(); as text) {
        <p class="notice manage__return" [class.notice--warning]="!returnOk()" role="status">
          <op-icon [name]="returnOk() ? 'check' : 'alert'" /><span>{{ text }}</span>
        </p>
      }

      @if (hookUrl(); as url) {
        <h3 i18n="@@manage.webhook.title">Nouvelles versions sans attendre</h3>
        <p class="muted small" i18n="@@manage.webhook.text">
          OpenParts relit ce dépôt régulièrement. Pour qu'un nouveau tag soit publié aussitôt,
          ajoutez ce webhook dans les réglages du dépôt (GitHub, GitLab, Forgejo, Gitea…), pour les
          événements « push » ou « tag ». Ni secret ni type de contenu particulier : OpenParts relit
          lui-même les tags du dépôt.
        </p>
        <code class="manage__code">{{ url }}</code>
      }

      <h3 i18n="@@manage.title">Gérer la pièce sur OpenParts</h3>
      @if (!session.known()) {
        <p class="muted small" i18n="@@manage.loading">Chargement…</p>
      } @else if (!session.enabled()) {
        <p class="muted small" i18n="@@manage.login-disabled">La connexion n'est pas activée sur cette instance d'OpenParts.</p>
      } @else if (!session.account()) {
        <p class="small" i18n="@@manage.login-intro">
          Connectez-vous avec votre compte de forge pour relire le dépôt à la demande, ou retirer
          la pièce du catalogue.
        </p>
        <a class="button" routerLink="/connexion" [queryParams]="{ retour: here() }" i18n="@@manage.login">Se connecter</a>
      } @else if (state(); as m) {
        @if (m.manages) {
          <p class="small" i18n="@@manage.manages"><op-icon name="check" /> Vous gérez cette pièce.</p>
          @if (m.hidden) {
            @if (m.hidden_by_manager) {
              <p class="small" i18n="@@manage.hidden-by-manager">Elle est retirée du catalogue à votre demande.</p>
              <button
                type="button"
                class="button button--primary"
                [disabled]="busy()"
                (click)="republish()"
                i18n="@@manage.republish"
              >
                Republier la pièce
              </button>
            } @else {
              <p class="small" i18n="@@manage.hidden-by-admin">
                Elle a été retirée par l'administration de la plateforme : contactez-la pour la
                republier.
              </p>
            }
          } @else {
            <div class="manage__actions">
              <button type="button" class="button" [disabled]="busy()" (click)="recheck()" i18n="@@manage.recheck">
                <op-icon name="reset" /> Relire le dépôt maintenant
              </button>
            </div>
            <form class="manage__hide" (submit)="hide($event, reason.value)">
              <label for="raison-retrait" i18n="@@manage.hide.label">Retirer la pièce du catalogue</label>
              <p class="muted small" i18n="@@manage.hide.help">
                Elle disparaît de la liste, de la recherche et de sa fiche. Vous pourrez la
                republier ensuite.
              </p>
              <textarea id="raison-retrait" #reason rows="2" maxlength="1000" required
                placeholder="Raison du retrait" i18n-placeholder="@@manage.hide.placeholder"></textarea>
              <button type="submit" class="button" [disabled]="busy()" i18n="@@manage.hide.submit">Retirer du catalogue</button>
            </form>
          }
        } @else {
          @if (m.providers.length) {
            <p class="small" i18n="@@manage.claim.intro-forge">Prouvez que vous administrez le dépôt de cette pièce :</p>
            <div class="manage__actions">
              @for (provider of m.providers; track provider.id) {
                <a
                  class="button button--primary"
                  [href]="session.loginUrl(provider.id, here(), slug())"
                  i18n="@@manage.claim.verify-with"
                >
                  Vérifier avec {{ provider.name }}
                </a>
              }
            </div>
            <p class="small" i18n="@@manage.claim.or-tag">Ou poussez un tag de vérification dans le dépôt :</p>
          } @else {
            <p class="small" i18n="@@manage.claim.intro-tag">
              Prouvez que vous administrez le dépôt de cette pièce en y poussant un tag de
              vérification :
            </p>
          }
          @if (m.claim?.tag; as tag) {
            <pre class="manage__code"><code>git tag {{ tag }}
git push origin {{ tag }}</code></pre>
            @if (m.claim.expires_at; as expires) {
              <p class="muted small" i18n="@@manage.claim.valid-until">Ce tag est valable jusqu'au {{ formatDate(expires) }}. Vous pourrez le supprimer ensuite.</p>
            }
            <button type="button" class="button" [disabled]="busy()" (click)="verify()" i18n="@@manage.claim.verify">
              J'ai poussé le tag : vérifier
            </button>
          } @else {
            <button type="button" class="button" [disabled]="busy()" (click)="startTag()" i18n="@@manage.claim.start">
              Obtenir un tag de vérification
            </button>
          }
        }
      } @else if (loadError(); as error) {
        <p class="notice" role="alert"><op-icon name="alert" /><span>{{ error }}</span></p>
      }

      @if (message(); as text) {
        <p class="manage__message small" role="status">{{ text }}</p>
      }
    </details>
  `,
})
export class ManagePanel {
  readonly slug = input.required<string>();
  readonly hookUrl = input<string | null>(null);
  /** Pièce retirée : seule la republication est proposée. */
  readonly gone = input(false);

  protected readonly session = inject(Session);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly destroyRef = inject(DestroyRef);
  private readonly document = inject(DOCUMENT);

  protected readonly state = signal<ManageOut | null>(null);
  protected readonly loadError = signal<string | null>(null);
  protected readonly busy = signal(false);
  protected readonly message = signal<string | null>(null);
  protected readonly formatDate = formatDate;

  private readonly returnFlag = toSignal(
    this.route.queryParamMap.pipe(
      map((params) => {
        const gestion = params.get('gestion');
        if (gestion) return `gestion=${gestion}`;
        const connexion = params.get('connexion');
        return connexion && connexion !== 'ok' ? `connexion=${connexion}` : null;
      }),
    ),
    { initialValue: null },
  );
  protected readonly returnMessage = computed(() => {
    const flag = this.returnFlag();
    return flag ? (RETURN_MESSAGES[flag] ?? null) : null;
  });
  protected readonly summaryText = computed(() =>
    this.gone()
      ? $localize`:@@manage.summary.gone:Vous gérez cette pièce ?`
      : $localize`:@@manage.summary.author:Vous êtes l’auteur ? Gérez cette pièce`,
  );
  protected readonly returnOk = computed(() => this.returnFlag() === 'gestion=ok');
  protected readonly open = computed(() => this.gone() || this.returnFlag() !== null);
  private readonly url = toSignal(
    this.router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      map(() => this.router.url),
    ),
    { initialValue: this.router.url },
  );
  /** Page actuelle, sans les paramètres de retour : destination après connexion. */
  protected readonly here = computed(() => {
    const tree = this.router.parseUrl(this.url());
    delete tree.queryParams['gestion'];
    delete tree.queryParams['connexion'];
    return this.router.serializeUrl(tree);
  });

  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    this.session.start();
    effect(() => {
      const account = this.session.account();
      const slug = this.slug();
      untracked(() => (account ? this.load(slug) : this.state.set(null)));
    });
    this.destroyRef.onDestroy(() => this.stopPolling());
  }

  protected startTag(): void {
    this.run(this.session.startTag(this.slug()), () => this.load(this.slug()));
  }

  protected verify(): void {
    this.message.set($localize`:@@manage.message.verifying:Vérification en cours : lecture des tags du dépôt…`);
    this.run(this.session.recheck(this.slug()), () => this.poll(POLLS));
  }

  protected recheck(): void {
    this.run(this.session.recheck(this.slug()), () =>
      this.message.set(
        $localize`:@@manage.message.recheck-requested:Relecture demandée : les nouveaux tags seront publiés dans quelques minutes.`,
      ),
    );
  }

  protected hide(event: Event, reason: string): void {
    event.preventDefault();
    if (!reason.trim()) return;
    this.run(this.session.hide(this.slug(), reason), () => {
      this.message.set($localize`:@@manage.message.hidden:La pièce est retirée du catalogue.`);
      this.reload();
    });
  }

  protected republish(): void {
    this.run(this.session.show(this.slug()), () => {
      this.message.set($localize`:@@manage.message.republished:La pièce est de nouveau publiée.`);
      this.reload();
    });
  }

  /** La fiche change d'état (publiée ou retirée) : rechargement complet, rendu serveur compris. */
  private reload(): void {
    this.document.defaultView?.location.assign(this.here());
  }

  private load(slug: string): void {
    this.session.manage(slug).subscribe({
      next: (state) => {
        this.state.set(state);
        this.loadError.set(null);
      },
      error: (error: unknown) =>
        this.loadError.set(
          error instanceof ApiError
            ? error.message
            : $localize`:@@manage.message.load-unexpected-error:erreur inattendue`,
        ),
    });
  }

  /** Relit l'état jusqu'à ce que le tag soit vu, ou abandonne après un délai. */
  private poll(remaining: number): void {
    this.stopPolling();
    this.timer = setTimeout(() => {
      this.session.manage(this.slug()).subscribe({
        next: (state) => {
          this.state.set(state);
          if (state.manages) {
            this.message.set(
              $localize`:@@manage.message.confirmed:C’est confirmé : vous gérez cette pièce. Vous pouvez supprimer le tag.`,
            );
          } else if (remaining > 1) {
            this.poll(remaining - 1);
          } else {
            this.message.set(
              $localize`:@@manage.message.tag-not-seen:Tag pas encore vu. Vérifiez qu’il est bien poussé dans le dépôt, puis réessayez.`,
            );
          }
        },
        error: () => this.message.set($localize`:@@manage.message.verify-interrupted:Vérification interrompue : réessayez.`),
      });
    }, POLL_MS);
  }

  private stopPolling(): void {
    if (this.timer !== null) clearTimeout(this.timer);
    this.timer = null;
  }

  private run<T>(source: Observable<T>, done: (value: T) => void): void {
    this.busy.set(true);
    source.subscribe({
      next: (value) => {
        this.busy.set(false);
        done(value);
      },
      error: (error: unknown) => {
        this.busy.set(false);
        this.message.set(
          error instanceof ApiError
            ? $localize`:@@manage.message.failed:Échec : ${error.message}:detail:.`
            : $localize`:@@manage.message.unexpected-failure:Échec inattendu.`,
        );
      },
    });
  }
}
