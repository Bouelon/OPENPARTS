import type { HttpInterceptorFn } from '@angular/common/http';
import { REQUEST, inject } from '@angular/core';

/**
 * Rendu serveur : transmet à l'API l'adresse du visiteur (en-tête
 * X-Forwarded-For reçu de Caddy), pour que la limite de débit compte par
 * visiteur et non pour le serveur de rendu dans son ensemble. L'API ne croit
 * cet en-tête que s'il vient d'un proxy de confiance (réseau interne).
 */
export const forwardedForInterceptor: HttpInterceptorFn = (request, next) => {
  const incoming = inject(REQUEST, { optional: true });
  const forwarded = incoming?.headers.get('x-forwarded-for');
  if (!forwarded) {
    return next(request);
  }
  return next(request.clone({ setHeaders: { 'X-Forwarded-For': forwarded } }));
};
