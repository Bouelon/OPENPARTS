import {
  ApplicationConfig,
  TransferState,
  inject,
  provideBrowserGlobalErrorListeners,
  provideZonelessChangeDetection,
} from '@angular/core';
import { provideHttpClient, withFetch, withInterceptors } from '@angular/common/http';
import { provideClientHydration, withNoHttpTransferCache } from '@angular/platform-browser';
import {
  provideRouter,
  withComponentInputBinding,
  withInMemoryScrolling,
} from '@angular/router';

import { routes } from './app.routes';
import { forwardedForInterceptor } from './core/forwarded-for';
import { languageHeaderInterceptor } from './core/language-header';
import { API_BASE_URL, DEFAULT_SITE_CONFIG, SITE_CONFIG, SITE_CONFIG_KEY } from './core/site-config';

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideZonelessChangeDetection(),
    provideRouter(
      routes,
      withComponentInputBinding(),
      withInMemoryScrolling({ scrollPositionRestoration: 'enabled', anchorScrolling: 'enabled' }),
    ),
    // Rendu serveur : l'adresse du visiteur suit les appels à l'API (sans effet dans le navigateur).
    provideHttpClient(withFetch(), withInterceptors([forwardedForInterceptor, languageHeaderInterceptor])),
    // Les réponses de l'API sont transmises par le client Api (voir core/api.ts).
    provideClientHydration(withNoHttpTransferCache()),
    { provide: API_BASE_URL, useValue: '/api' },
    {
      provide: SITE_CONFIG,
      useFactory: () => inject(TransferState).get(SITE_CONFIG_KEY, DEFAULT_SITE_CONFIG),
    },
  ],
};
