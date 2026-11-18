import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { REQUEST } from '@angular/core';
import { TestBed } from '@angular/core/testing';

import { forwardedForInterceptor } from './forwarded-for';

function setup(request: Request | null) {
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(withInterceptors([forwardedForInterceptor])),
      provideHttpClientTesting(),
      { provide: REQUEST, useValue: request },
    ],
  });
  return { http: TestBed.inject(HttpClient), backend: TestBed.inject(HttpTestingController) };
}

describe('forwardedForInterceptor', () => {
  it('transmet l’adresse du visiteur à l’API', () => {
    const { http, backend } = setup(
      new Request('http://web:4000/p/x', { headers: { 'X-Forwarded-For': '203.0.113.7' } }),
    );
    http.get('http://api:8000/pieces').subscribe();
    expect(backend.expectOne('http://api:8000/pieces').request.headers.get('X-Forwarded-For')).toBe(
      '203.0.113.7',
    );
  });

  it('n’invente rien sans requête entrante', () => {
    const { http, backend } = setup(null);
    http.get('http://api:8000/pieces').subscribe();
    expect(backend.expectOne('http://api:8000/pieces').request.headers.has('X-Forwarded-For')).toBe(false);
  });
});
