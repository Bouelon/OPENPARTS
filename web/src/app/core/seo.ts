import { DOCUMENT } from '@angular/common';
import { Injectable, LOCALE_ID, inject } from '@angular/core';
import { Meta, Title } from '@angular/platform-browser';

import { DEFAULT_LANGUAGE, LANGUAGES, Language, languageOf, localizedPath } from './i18n';
import { SITE_CONFIG, trimSlash } from './site-config';

export interface PageMeta {
  /** Titre propre à la page (le nom du site est ajouté). */
  readonly title: string;
  readonly description: string;
  /** Chemin canonique, sans préfixe de langue, par exemple « /p/github.com/atelier/cale ». */
  readonly path: string;
  /** Image de partage (adresse absolue). */
  readonly image?: string | null;
  /** Page à ne pas indexer (recherches, 404). */
  readonly noindex?: boolean;
}

const SITE_NAME = 'OpenParts';

/**
 * Titre, description, lien canonique, liens vers les autres langues (hreflang)
 * et balises de partage de chaque page.
 */
@Injectable({ providedIn: 'root' })
export class Seo {
  private readonly title = inject(Title);
  private readonly meta = inject(Meta);
  private readonly document = inject(DOCUMENT);
  private readonly config = inject(SITE_CONFIG);
  private readonly language = languageOf(inject(LOCALE_ID));

  set(page: PageMeta): void {
    const fullTitle = page.title === SITE_NAME ? SITE_NAME : `${page.title} · ${SITE_NAME}`;
    const url = this.absolute(page.path, this.language);
    this.title.setTitle(fullTitle);
    this.meta.updateTag({ name: 'description', content: page.description });
    this.meta.updateTag({ name: 'robots', content: page.noindex ? 'noindex' : 'index, follow' });
    this.meta.updateTag({ property: 'og:site_name', content: SITE_NAME });
    this.meta.updateTag({ property: 'og:title', content: fullTitle });
    this.meta.updateTag({ property: 'og:description', content: page.description });
    this.meta.updateTag({ property: 'og:url', content: url });
    this.meta.updateTag({ property: 'og:type', content: 'website' });
    this.meta.updateTag({ property: 'og:locale', content: this.language.ogLocale });
    if (page.image) {
      this.meta.updateTag({ property: 'og:image', content: page.image });
    } else {
      this.meta.removeTag("property='og:image'");
    }
    this.canonical(page.noindex ? null : url);
    this.alternates(page.noindex ? null : page.path);
  }

  private absolute(path: string, language: Language): string {
    return `${trimSlash(this.config.siteUrl)}${localizedPath(path, language)}`;
  }

  /** Liens <link rel="alternate" hreflang> vers la même page dans chaque langue. */
  private alternates(path: string | null): void {
    const head = this.document.head;
    head.querySelectorAll('link[rel="alternate"][hreflang]').forEach((link) => link.remove());
    if (path === null) {
      return;
    }
    const targets = [
      ...LANGUAGES.map((language) => [language.code, language] as const),
      ['x-default', DEFAULT_LANGUAGE] as const,
    ];
    for (const [hreflang, language] of targets) {
      const link = this.document.createElement('link');
      link.rel = 'alternate';
      link.hreflang = hreflang;
      link.href = this.absolute(path, language);
      head.appendChild(link);
    }
  }

  private canonical(url: string | null): void {
    const head = this.document.head;
    let link = head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
    if (url === null) {
      link?.remove();
      return;
    }
    if (!link) {
      link = this.document.createElement('link');
      link.rel = 'canonical';
      head.appendChild(link);
    }
    link.href = url;
  }
}
