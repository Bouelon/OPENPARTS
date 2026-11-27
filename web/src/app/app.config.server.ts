import {
  ApplicationConfig,
  TransferState,
  inject,
  mergeApplicationConfig,
  provideEnvironmentInitializer,
} from '@angular/core';
import { provideServerRendering, withRoutes } from '@angular/ssr';

import { appConfig } from './app.config';
import { serverRoutes } from './app.routes.server';
import {
  API_BASE_URL,
  DEFAULT_SITE_CONFIG,
  SITE_CONFIG,
  SITE_CONFIG_KEY,
  type SiteConfig,
  optionalText,
  trimSlash,
} from './core/site-config';

/** Configuration lue dans l'environnement du serveur de rendu. */
function serverSiteConfig(): SiteConfig {
  return {
    siteUrl: trimSlash(process.env['OPENPARTS_SITE_URL'] ?? DEFAULT_SITE_CONFIG.siteUrl),
    sourceUrl: process.env['OPENPARTS_SOURCE_URL'] ?? DEFAULT_SITE_CONFIG.sourceUrl,
    contactEmail: optionalText(process.env['OPENPARTS_CONTACT_EMAIL']),
    publisher: optionalText(process.env['OPENPARTS_PUBLISHER']),
    hosting: optionalText(process.env['OPENPARTS_HOSTING']),
  };
}

const serverConfig: ApplicationConfig = {
  providers: [
    provideServerRendering(withRoutes(serverRoutes)),
    {
      provide: API_BASE_URL,
      useFactory: () => process.env['OPENPARTS_API_INTERNAL_URL'] ?? 'http://127.0.0.1:8000',
    },
    { provide: SITE_CONFIG, useFactory: serverSiteConfig },
    // Transmet la configuration au navigateur avec la page rendue.
    provideEnvironmentInitializer(() => {
      inject(TransferState).set(SITE_CONFIG_KEY, inject(SITE_CONFIG));
    }),
  ],
};

export const config = mergeApplicationConfig(appConfig, serverConfig);
