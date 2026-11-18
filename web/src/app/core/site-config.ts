import { InjectionToken, makeStateKey } from '@angular/core';

/** Configuration publique du site, fixée par le serveur et transmise au navigateur. */
export interface SiteConfig {
  /** Adresse publique du site, sans « / » final (liens canoniques, partage). */
  readonly siteUrl: string;
  /** Code source de la plateforme (AGPL-3.0, section 13). */
  readonly sourceUrl: string;
}

export const DEFAULT_SITE_CONFIG: SiteConfig = {
  siteUrl: 'http://localhost:8080',
  sourceUrl: 'https://github.com/Bouelon/OPENPARTS',
};

export const SITE_CONFIG = new InjectionToken<SiteConfig>('SITE_CONFIG');

/** Clé de transfert de la configuration du serveur vers le navigateur. */
export const SITE_CONFIG_KEY = makeStateKey<SiteConfig>('openparts.site-config');

/**
 * Adresse de base de l'API : « /api » dans le navigateur (même origine, derrière
 * Caddy) ; adresse interne sur le serveur (OPENPARTS_API_INTERNAL_URL).
 */
export const API_BASE_URL = new InjectionToken<string>('API_BASE_URL');

/** Retire le « / » final d'une adresse. */
export function trimSlash(url: string): string {
  return url.replace(/\/+$/, '');
}
