import { InjectionToken, makeStateKey } from '@angular/core';

/** Configuration publique du site, fixée par le serveur et transmise au navigateur. */
export interface SiteConfig {
  /** Adresse publique du site, sans « / » final (liens canoniques, partage). */
  readonly siteUrl: string;
  /** Code source de la plateforme (AGPL-3.0, section 13). */
  readonly sourceUrl: string;
  /** Adresse de contact (mentions légales, demandes de retrait, données personnelles). */
  readonly contactEmail: string | null;
  /** Éditeur du site ; null : particulier non professionnel, identité confiée à l'hébergeur. */
  readonly publisher: string | null;
  /** Hébergeur : nom, adresse, téléphone, sur une ligne. */
  readonly hosting: string | null;
}

export const DEFAULT_SITE_CONFIG: SiteConfig = {
  siteUrl: 'http://localhost:8080',
  sourceUrl: 'https://github.com/Bouelon/OPENPARTS',
  contactEmail: null,
  publisher: null,
  hosting: null,
};

/** Variable d'environnement facultative : vide ou absente donne null. */
export function optionalText(value: string | undefined): string | null {
  const text = value?.trim();
  return text ? text : null;
}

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
