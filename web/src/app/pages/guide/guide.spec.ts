import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { DEFAULT_SITE_CONFIG, SITE_CONFIG } from '../../core/site-config';
import { GuidePage } from './guide';

function render(): HTMLElement {
  TestBed.configureTestingModule({
    providers: [
      provideRouter([]),
      {
        provide: SITE_CONFIG,
        useValue: { ...DEFAULT_SITE_CONFIG, siteUrl: 'https://pieces.exemple.fr', contactEmail: 'contact@exemple.fr' },
      },
    ],
  });
  const fixture = TestBed.createComponent(GuidePage);
  fixture.detectChanges();
  return fixture.nativeElement as HTMLElement;
}

describe('page « Comment ça marche »', () => {
  it('explique le principe, la fiche, l’origine des pièces et la participation', () => {
    const root = render();
    expect(root.querySelector('h1')?.textContent).toBe('Comment ça marche');
    const headings = [...root.querySelectorAll('h2')].map((h) => h.textContent?.trim());
    expect(headings).toEqual(['Le principe', "Sur la fiche d'une pièce", "D'où viennent les pièces", 'Participer']);
    // Chaque entrée du sommaire mène à une section de la page.
    for (const link of root.querySelectorAll<HTMLAnchorElement>('.guide__toc a')) {
      expect(root.querySelector(link.getAttribute('href') ?? '')).not.toBeNull();
    }
  });

  it('donne un manifeste d’exemple et la commande d’ajout avec l’adresse du site', () => {
    const blocks = [...render().querySelectorAll('pre code')].map((c) => c.textContent ?? '');
    expect(blocks[0]).toContain('entrypoint: src/piece.scad');
    expect(blocks[1]).toContain('curl -X POST https://pieces.exemple.fr/api/pieces');
    expect(blocks[1]).toContain('"repo_url"');
  });

  it('nomme les trancheurs et l’adresse de contact pour un retrait', () => {
    const root = render();
    expect(root.textContent).toContain('PrusaSlicer, OrcaSlicer, Bambu Studio');
    expect(root.querySelector('a[href="mailto:contact@exemple.fr"]')).not.toBeNull();
  });
});
