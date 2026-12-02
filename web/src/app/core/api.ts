import { HttpClient, HttpErrorResponse, HttpParams } from '@angular/common/http';
import {
  Injectable,
  PLATFORM_ID,
  TransferState,
  inject,
  makeStateKey,
} from '@angular/core';
import { isPlatformServer } from '@angular/common';
import { Observable, catchError, map, of, tap, throwError } from 'rxjs';

import type {
  PieceDetail,
  PieceList,
  SearchOut,
  SimilarCard,
  VersionDetail,
} from '../api/generated';
import { API_BASE_URL, trimSlash } from './site-config';

export type QueryValue = string | number | boolean | readonly string[] | undefined | null;
export type Query = Readonly<Record<string, QueryValue>>;

/** Erreur d'API réduite à ce qui sert à l'affichage. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }

  get notFound(): boolean {
    return this.status === 404;
  }

  /** Pièce retirée du catalogue (demande de l'auteur ou demande légale). */
  get gone(): boolean {
    return this.status === 410;
  }

  /** Limite de débit atteinte : réessayer un peu plus tard. */
  get tooMany(): boolean {
    return this.status === 429;
  }
}

/** Paramètres de requête stables (clés triées, valeurs vides ignorées). */
export function toParams(query: Query = {}): HttpParams {
  let params = new HttpParams();
  for (const key of Object.keys(query).sort()) {
    const value = query[key];
    if (value === undefined || value === null || value === '' || value === false) {
      continue;
    }
    const values = Array.isArray(value) ? value : [String(value)];
    for (const item of values) {
      params = params.append(key, item);
    }
  }
  return params;
}

/**
 * Client de l'API OpenParts.
 *
 * Les réponses obtenues pendant le rendu serveur sont transmises au navigateur
 * (TransferState) sous une clé indépendante de l'adresse : le serveur appelle
 * l'API en interne, le navigateur via « /api », et l'hydratation ne refait pas
 * les mêmes requêtes.
 */
/** Geste compté sur un fichier. */
export type ClickAction = 'download' | 'slicer';

@Injectable({ providedIn: 'root' })
export class Api {
  private readonly http = inject(HttpClient);
  private readonly state = inject(TransferState);
  private readonly base = trimSlash(inject(API_BASE_URL));
  private readonly server = isPlatformServer(inject(PLATFORM_ID));

  listPieces(query: Query): Observable<PieceList> {
    return this.get<PieceList>('/pieces', query);
  }

  search(query: Query): Observable<SearchOut> {
    return this.get<SearchOut>('/search', query);
  }

  pieceBySlug(host: string, owner: string, repo: string): Observable<PieceDetail> {
    const path = [host, owner, repo].map(encodeURIComponent).join('/');
    return this.get<PieceDetail>(`/pieces/by-slug/${path}`);
  }

  /** Pièces dont la vignette ressemble le plus à celle de la pièce (liste vide sans vecteur). */
  similar(pieceId: string, limit = 6): Observable<SimilarCard[]> {
    return this.get<SimilarCard[]>(`/pieces/${encodeURIComponent(pieceId)}/similar`, { limit });
  }

  version(pieceId: string, tag: string): Observable<VersionDetail> {
    return this.get<VersionDetail>(
      `/pieces/${encodeURIComponent(pieceId)}/versions/${encodeURIComponent(tag)}`,
    );
  }

  /**
   * Signale un clic sur « Télécharger » ou « Ouvrir dans le trancheur » (seule mesure
   * fiable des téléchargements). Envoi en arrière-plan, qui survit au changement de
   * page ; sans réponse attendue ni identifiant du visiteur.
   */
  recordClick(fileId: string, action: ClickAction): void {
    if (this.server || typeof navigator === 'undefined') return;
    const url = `${this.base}/files/${encodeURIComponent(fileId)}/clicks?action=${action}`;
    try {
      if (navigator.sendBeacon?.(url)) return;
      void fetch(url, { method: 'POST', keepalive: true }).catch(() => undefined);
    } catch {
      // Le comptage ne doit jamais gêner le téléchargement.
    }
  }

  private get<T>(path: string, query: Query = {}): Observable<T> {
    const params = toParams(query);
    const relative = params.keys().length ? `${path}?${params.toString()}` : path;
    const key = makeStateKey<T>(`api:${relative}`);

    if (!this.server && this.state.hasKey(key)) {
      const cached = this.state.get(key, null as T);
      this.state.remove(key);
      return of(cached);
    }

    return this.http.get<T>(`${this.base}${path}`, { params }).pipe(
      tap((value) => {
        if (this.server) {
          this.state.set(key, value);
        }
      }),
      catchError((error: unknown) => throwError(() => toApiError(error))),
    );
  }
}

function toApiError(error: unknown): ApiError {
  if (error instanceof HttpErrorResponse) {
    const detail: unknown = error.error?.detail;
    const message = typeof detail === 'string' ? detail : $localize`:@@api.error.noResponse:le service ne répond pas`;
    return new ApiError(error.status, message);
  }
  return new ApiError(0, $localize`:@@api.error.unexpected:erreur inattendue`);
}

/** Résultat à afficher : données, erreur, ou chargement en cours. */
export type Loaded<T> =
  | { readonly state: 'loading' }
  | { readonly state: 'ready'; readonly value: T }
  | { readonly state: 'error'; readonly error: ApiError };

/** Transforme un flux de données en états affichables. */
export function loaded<T>(source: Observable<T>): Observable<Loaded<T>> {
  return source.pipe(
    map((value): Loaded<T> => ({ state: 'ready', value })),
    catchError((error: unknown) =>
      of<Loaded<T>>({
        state: 'error',
        error: error instanceof ApiError ? error : new ApiError(0, $localize`:@@api.error.unexpected:erreur inattendue`),
      }),
    ),
  );
}
