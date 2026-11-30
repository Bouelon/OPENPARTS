import type { HttpInterceptorFn } from '@angular/common/http';
import { LOCALE_ID, inject } from '@angular/core';

import { languageOf } from './i18n';

/**
 * Demande à l'API ses messages d'erreur dans la langue de la page (en-tête
 * Accept-Language), et non dans celle du navigateur : un visiteur de « /en/ »
 * lit les erreurs en anglais, celui de la racine en français.
 */
export const languageHeaderInterceptor: HttpInterceptorFn = (request, next) => {
  const language = languageOf(inject(LOCALE_ID));
  return next(request.clone({ setHeaders: { 'Accept-Language': language.code } }));
};
