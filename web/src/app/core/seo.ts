import { DOCUMENT } from '@angular/common';
import { Injectable, inject } from '@angular/core';
import { Meta, Title } from '@angular/platform-browser';

import { SITE_CONFIG, trimSlash } from './site-config';

export interface PageMeta {
  /** Titre propre à la page (le nom du site est ajouté). */
  readonly title: string;
  readonly description: string;
  /** Chemin canonique, par exemple « /p/github.com/atelier/cale ». */
  readonly path: string;
  /** Image de partage (adresse absolue). */
  readonly image?: string | null;
  /** Page à ne pas indexer (recherches, 404). */
  readonly noindex?: boolean;
}

const SITE_NAME = 'OpenParts';

/** Titre, description, lien canonique et balises de partage de chaque page. */
@Injectable({ providedIn: 'root' })
export class Seo {
  private readonly title = inject(Title);
  private readonly meta = inject(Meta);
  private readonly document = inject(DOCUMENT);
  private readonly config = inject(SITE_CONFIG);

  set(page: PageMeta): void {
    const fullTitle = page.title === SITE_NAME ? SITE_NAME : `${page.title} · ${SITE_NAME}`;
    const url = `${trimSlash(this.config.siteUrl)}${page.path}`;
    this.title.setTitle(fullTitle);
    this.meta.updateTag({ name: 'description', content: page.description });
    this.meta.updateTag({ name: 'robots', content: page.noindex ? 'noindex' : 'index, follow' });
    this.meta.updateTag({ property: 'og:site_name', content: SITE_NAME });
    this.meta.updateTag({ property: 'og:title', content: fullTitle });
    this.meta.updateTag({ property: 'og:description', content: page.description });
    this.meta.updateTag({ property: 'og:url', content: url });
    this.meta.updateTag({ property: 'og:type', content: 'website' });
    if (page.image) {
      this.meta.updateTag({ property: 'og:image', content: page.image });
    } else {
      this.meta.removeTag("property='og:image'");
    }
    this.canonical(page.noindex ? null : url);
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
