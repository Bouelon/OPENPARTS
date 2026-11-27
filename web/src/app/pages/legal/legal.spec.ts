import { type Type } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { DEFAULT_SITE_CONFIG, SITE_CONFIG, type SiteConfig, optionalText } from '../../core/site-config';
import { LegalNoticePage } from './legal-notice';
import { PrivacyPage } from './privacy';
import { TermsPage } from './terms';

function render<T>(component: Type<T>, config: Partial<SiteConfig> = {}): HTMLElement {
  TestBed.configureTestingModule({
    providers: [provideRouter([]), { provide: SITE_CONFIG, useValue: { ...DEFAULT_SITE_CONFIG, ...config } }],
  });
  const fixture = TestBed.createComponent(component);
  fixture.detectChanges();
  return fixture.nativeElement as HTMLElement;
}

describe('pages légales', () => {
  const contact = { contactEmail: 'openparts@exemple.fr', hosting: 'Hébergeur SAS, 1 rue X, Paris' };

  it('mentions légales : particulier anonyme, contact et hébergeur', () => {
    const root = render(LegalNoticePage, contact);
    expect(root.querySelector('h1')?.textContent).toBe('Mentions légales');
    expect(root.textContent).toContain('particulier, à titre non professionnel');
    expect(root.textContent).toContain('Hébergeur SAS, 1 rue X, Paris');
    const mail = root.querySelector<HTMLAnchorElement>('a[href^="mailto:"]');
    expect(mail?.getAttribute('href')).toBe('mailto:openparts@exemple.fr');
  });

  it('mentions légales : éditeur nommé', () => {
    const root = render(LegalNoticePage, { ...contact, publisher: 'Atelier Exemple, 2 place Y, Lyon' });
    expect(root.textContent).toContain('Atelier Exemple, 2 place Y, Lyon');
    expect(root.textContent).not.toContain('à titre non professionnel');
  });

  it('sans contact configuré, la page reste lisible', () => {
    const root = render(LegalNoticePage);
    expect(root.querySelector('a[href^="mailto:"]')).toBeNull();
    expect(root.textContent).toContain('Hébergeur non renseigné');
  });

  it('confidentialité : cookies et droits', () => {
    const root = render(PrivacyPage, contact);
    expect(root.querySelector('h1')?.textContent).toBe('Politique de confidentialité');
    for (const cookie of ['op_session', 'XSRF-TOKEN', 'op_oauth']) {
      expect(root.textContent).toContain(cookie);
    }
    expect(root.textContent).toContain('CNIL');
  });

  it('conditions : procédure de retrait avec le contact', () => {
    const root = render(TermsPage, contact);
    expect(root.querySelector('h1')?.textContent).toBe("Conditions d'utilisation");
    expect(root.textContent).toContain('Signalement et retrait');
    expect(root.querySelector('a[href="mailto:openparts@exemple.fr"]')).not.toBeNull();
  });
});

describe('optionalText', () => {
  it('vide ou absent donne null', () => {
    expect(optionalText(undefined)).toBeNull();
    expect(optionalText('   ')).toBeNull();
    expect(optionalText(' a ')).toBe('a');
  });
});
