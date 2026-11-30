import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { LOCALE_ID } from '@angular/core';
import { TestBed } from '@angular/core/testing';

import { languageHeaderInterceptor } from './language-header';

function setup(locale: string) {
  TestBed.resetTestingModule();
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(withInterceptors([languageHeaderInterceptor])),
      provideHttpClientTesting(),
      { provide: LOCALE_ID, useValue: locale },
    ],
  });
  return { http: TestBed.inject(HttpClient), backend: TestBed.inject(HttpTestingController) };
}

describe('languageHeaderInterceptor', () => {
  it('demande les messages de l’API dans la langue de la page', () => {
    const cases: [string, string][] = [
      ['en', 'en'],
      ['en-GB', 'en'],
      ['fr', 'fr'],
    ];
    for (const [locale, expected] of cases) {
      const { http, backend } = setup(locale);
      http.get('/api/pieces').subscribe();
      expect(backend.expectOne('/api/pieces').request.headers.get('Accept-Language')).toBe(expected);
    }
  });
});
