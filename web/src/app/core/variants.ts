import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, throwError } from 'rxjs';

import type { Parameter, VariantOut } from '../api/generated';
import { ApiError } from './api';
import { localeTag } from './format';
import { API_BASE_URL, trimSlash } from './site-config';

export type ParameterValue = number | boolean | string;
export type ParameterValues = Record<string, ParameterValue>;

/** Variantes d'une version (personnalisateur), appelées depuis le navigateur. */
@Injectable({ providedIn: 'root' })
export class Variants {
  private readonly http = inject(HttpClient);
  private readonly base = trimSlash(inject(API_BASE_URL));

  request(pieceId: string, tag: string, parameters: ParameterValues): Observable<VariantOut> {
    return this.http
      .post<VariantOut>(this.path(pieceId, tag), { parameters })
      .pipe(catchError(toError));
  }

  get(pieceId: string, tag: string, hash: string): Observable<VariantOut> {
    return this.http
      .get<VariantOut>(`${this.path(pieceId, tag)}/${encodeURIComponent(hash)}`)
      .pipe(catchError(toError));
  }

  private path(pieceId: string, tag: string): string {
    return `${this.base}/pieces/${encodeURIComponent(pieceId)}/versions/${encodeURIComponent(tag)}/variants`;
  }
}

/** Valeurs par défaut des paramètres. */
export function defaultValues(parameters: readonly Parameter[]): ParameterValues {
  return Object.fromEntries(parameters.map((p) => [p.name, p.default]));
}

/** Pas d'un curseur : 1 pour un entier, sinon environ un centième de la plage. */
export function sliderStep(parameter: Parameter): number {
  if (parameter.type === 'integer') return 1;
  const { min, max } = parameter;
  if (typeof min !== 'number' || typeof max !== 'number' || max <= min) return 0.1;
  const raw = (max - min) / 100;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].map((m) => m * magnitude).find((step) => step >= raw) ?? raw;
}

/** Valeur saisie convertie selon le type du paramètre (null si illisible). */
export function parseValue(parameter: Parameter, input: string | boolean): ParameterValue | null {
  switch (parameter.type) {
    case 'boolean':
      return Boolean(input);
    case 'string':
      return String(input);
    case 'enum': {
      const choice = (parameter.choices ?? []).find((c) => String(c) === String(input));
      return choice ?? null;
    }
    default: {
      const text = String(input).trim().replace(',', '.');
      if (text === '') return null;
      const value = Number(text);
      if (!Number.isFinite(value)) return null;
      return parameter.type === 'integer' ? Math.round(value) : value;
    }
  }
}

/** Problème d'une valeur, avant envoi (les mêmes contrôles sont refaits par l'API). */
export function valueProblem(parameter: Parameter, value: ParameterValue | null): string | null {
  if (value === null) return $localize`:@@variants.problem.unreadable:valeur illisible`;
  if (typeof value === 'number') {
    if (typeof parameter.min === 'number' && value < parameter.min) return $localize`:@@variants.problem.min:au moins ${format(parameter.min)}:min:`;
    if (typeof parameter.max === 'number' && value > parameter.max) return $localize`:@@variants.problem.max:au plus ${format(parameter.max)}:max:`;
  }
  if (typeof value === 'string' && value.length > 200) return $localize`:@@variants.problem.tooLong:200 caractères au plus`;
  return null;
}

function format(value: number): string {
  return value.toLocaleString(localeTag());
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
