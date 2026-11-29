import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { LOCALE_ID, PLATFORM_ID } from '@angular/core';
import { TestBed } from '@angular/core/testing';

import { Session } from './session';
import { API_BASE_URL } from './site-config';

function session(locale: string): Session {
  TestBed.resetTestingModule();
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(),
      provideHttpClientTesting(),
      { provide: API_BASE_URL, useValue: '/api' },
      { provide: PLATFORM_ID, useValue: 'browser' },
      { provide: LOCALE_ID, useValue: locale },
    ],
  });
  return TestBed.inject(Session);
}

function nextOf(url: string): string | null {
  return new URL(url, 'https://exemple.test').searchParams.get('next');
}

describe('adresse de connexion', () => {
  it('revient sur la page d’origine en français', () => {
    const url = session('fr').loginUrl('codeberg', '/p/codeberg.org/openparts/tasse');
    expect(url.startsWith('/api/auth/login/codeberg?')).toBe(true);
    expect(nextOf(url)).toBe('/p/codeberg.org/openparts/tasse');
  });

  it('garde la langue anglaise au retour', () => {
    expect(nextOf(session('en').loginUrl('codeberg', '/recherche?q=cale'))).toBe('/en/recherche?q=cale');
    expect(nextOf(session('en').loginUrl('codeberg', '/'))).toBe('/en/');
  });

  it('ne double pas un préfixe déjà présent et transmet la demande de gestion', () => {
    const url = session('en').loginUrl('codeberg', '/en/p/a/b/c', 'a/b/c');
    expect(nextOf(url)).toBe('/en/p/a/b/c');
    expect(new URL(url, 'https://exemple.test').searchParams.get('claim')).toBe('a/b/c');
  });
});
