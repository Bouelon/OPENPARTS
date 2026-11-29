import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, LOCALE_ID, PLATFORM_ID, computed, inject, signal } from '@angular/core';
import { isPlatformBrowser } from '@angular/common';
import { Observable, catchError, tap, throwError } from 'rxjs';

import type {
  AccountOut,
  AuthConfigOut,
  CheckOut,
  ClaimOut,
  ManageOut,
  MeOut,
  ProviderOut,
} from '../api/generated';
import { ApiError } from './api';
import { languageOf, localizedPath, stripLanguagePrefix } from './i18n';
import { API_BASE_URL, trimSlash } from './site-config';

/**
 * Compte connecté et gestion des pièces. Tout se passe dans le navigateur : le
 * rendu serveur ne voit jamais le cookie de session, et la page servie est la
 * même pour tous les visiteurs.
 *
 * Les requêtes qui modifient quelque chose portent l'en-tête X-XSRF-TOKEN,
 * ajouté par HttpClient à partir du cookie XSRF-TOKEN posé à la connexion.
 */
@Injectable({ providedIn: 'root' })
export class Session {
  private readonly http = inject(HttpClient);
  private readonly base = trimSlash(inject(API_BASE_URL));
  private readonly browser = isPlatformBrowser(inject(PLATFORM_ID));
  private readonly language = languageOf(inject(LOCALE_ID));

  /** Compte connecté ; `undefined` tant que ce n'est pas connu (et sur le serveur). */
  readonly account = signal<AccountOut | null | undefined>(undefined);
  readonly providers = signal<readonly ProviderOut[]>([]);
  readonly enabled = signal(false);
  readonly known = computed(() => this.account() !== undefined);

  private started = false;

  /** Charge le compte et les forges de connexion (une fois, dans le navigateur). */
  start(): void {
    if (!this.browser || this.started) return;
    this.started = true;
    this.http.get<AuthConfigOut>(`${this.base}/auth/providers`).subscribe({
      next: (config) => {
        this.enabled.set(config.enabled);
        this.providers.set(config.providers);
      },
      error: () => this.enabled.set(false),
    });
    this.http.get<MeOut>(`${this.base}/auth/me`).subscribe({
      next: (me) => this.account.set(me.account ?? null),
      error: () => this.account.set(null),
    });
  }

  /**
   * Adresse de connexion par une forge ; `claim` demande aussi la preuve de gestion.
   * `next` est un chemin du routeur : on y remet le préfixe de la langue affichée,
   * pour revenir sur la même page dans la même langue (« /p/x » → « /en/p/x »).
   */
  loginUrl(providerId: string, next: string, claim?: string): string {
    const back = localizedPath(stripLanguagePrefix(next), this.language);
    const params = new URLSearchParams({ next: back });
    if (claim) params.set('claim', claim);
    return `${this.base}/auth/login/${encodeURIComponent(providerId)}?${params.toString()}`;
  }

  logout(): Observable<void> {
    return this.http.post<void>(`${this.base}/auth/logout`, null).pipe(
      tap(() => this.account.set(null)),
      catchError(toError),
    );
  }

  manage(slug: string): Observable<ManageOut> {
    return this.http.get<ManageOut>(this.managePath(slug)).pipe(catchError(toError));
  }

  startTag(slug: string): Observable<ClaimOut> {
    return this.http.post<ClaimOut>(`${this.managePath(slug)}/tag`, null).pipe(catchError(toError));
  }

  recheck(slug: string): Observable<CheckOut> {
    return this.http.post<CheckOut>(`${this.managePath(slug)}/relecture`, null).pipe(catchError(toError));
  }

  hide(slug: string, reason: string): Observable<void> {
    return this.http
      .post<void>(`${this.managePath(slug)}/retrait`, { reason })
      .pipe(catchError(toError));
  }

  show(slug: string): Observable<void> {
    return this.http.post<void>(`${this.managePath(slug)}/republication`, null).pipe(catchError(toError));
  }

  private managePath(slug: string): string {
    return `${this.base}/pieces/by-slug/${slug.split('/').map(encodeURIComponent).join('/')}/gestion`;
  }
}

function toError(error: unknown): Observable<never> {
  if (error instanceof HttpErrorResponse) {
    const detail: unknown = error.error?.detail;
    return throwError(
      () => new ApiError(error.status, typeof detail === 'string' ? detail : $localize`:@@api.error.noResponse:le service ne répond pas`),
    );
  }
  return throwError(() => new ApiError(0, $localize`:@@api.error.unexpected:erreur inattendue`));
}
