import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { PLATFORM_ID, TransferState, makeStateKey } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';
import { vi } from 'vitest';

import { Api, ApiError, loaded, toParams } from './api';
import { API_BASE_URL } from './site-config';

function setup(platform: 'browser' | 'server'): { api: Api; http: HttpTestingController; state: TransferState } {
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(),
      provideHttpClientTesting(),
      { provide: API_BASE_URL, useValue: platform === 'server' ? 'http://api:8000/' : '/api' },
      { provide: PLATFORM_ID, useValue: platform },
    ],
  });
  return {
    api: TestBed.inject(Api),
    http: TestBed.inject(HttpTestingController),
    state: TestBed.inject(TransferState),
  };
}

describe('client de l’API', () => {
  it('construit des paramètres stables et ignore les valeurs vides', () => {
    const params = toParams({ q: '', page: 2, tag: ['b', 'a'], free: false, validated: true, x: null });
    expect(params.toString()).toBe('page=2&tag=b&tag=a&validated=true');
  });

  it('appelle l’API sous /api dans le navigateur', async () => {
    const { api, http } = setup('browser');
    const result = firstValueFrom(api.search({ q: 'cale' }));
    http.expectOne('/api/search?q=cale').flush({ items: [], total: 0 });
    expect(await result).toEqual({ items: [], total: 0 });
    http.verify();
  });

  it('transmet les réponses du rendu serveur au navigateur', async () => {
    const { api, http, state } = setup('server');
    const result = firstValueFrom(api.listPieces({ sort: 'recent' }));
    http.expectOne('http://api:8000/pieces?sort=recent').flush({ items: [], total: 1 });
    await result;
    expect(state.get(makeStateKey<unknown>('api:/pieces?sort=recent'), null)).toEqual({ items: [], total: 1 });
  });

  it('réutilise une réponse transmise sans refaire la requête', async () => {
    const { api, http, state } = setup('browser');
    state.set(makeStateKey<{ id: string }>('api:/pieces/by-slug/github.com/a/b'), { id: 'x' });
    expect(await firstValueFrom(api.pieceBySlug('github.com', 'a', 'b'))).toEqual({ id: 'x' });
    http.verify();
    // Consommée une seule fois : la navigation suivante interroge l’API.
    const again = firstValueFrom(api.pieceBySlug('github.com', 'a', 'b'));
    http.expectOne('/api/pieces/by-slug/github.com/a/b').flush({ id: 'y' });
    expect(await again).toEqual({ id: 'y' });
  });

  it('demande les pièces semblables d’une pièce', async () => {
    const { api, http } = setup('browser');
    const result = firstValueFrom(api.similar('p 1', 4));
    http.expectOne('/api/pieces/p%201/similar?limit=4').flush([{ id: 'q', score: 0.9 }]);
    expect(await result).toEqual([{ id: 'q', score: 0.9 }]);
    http.verify();
  });

  it('rend les erreurs lisibles', async () => {
    const { api, http } = setup('browser');
    const result = firstValueFrom(loaded(api.version('p', 'v9')));
    http.expectOne('/api/pieces/p/versions/v9').flush({ detail: 'version introuvable' }, { status: 404, statusText: 'Not Found' });
    const value = await result;
    expect(value.state).toBe('error');
    if (value.state === 'error') {
      expect(value.error).toBeInstanceOf(ApiError);
      expect(value.error.notFound).toBe(true);
      expect(value.error.message).toBe('version introuvable');
    }
  });
});

describe('comptage des clics', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('signale un clic en arrière-plan, sans requête HttpClient', () => {
    const beacon = vi.fn(() => true);
    vi.stubGlobal('navigator', { sendBeacon: beacon });
    const { api, http } = setup('browser');
    api.recordClick('f 1', 'slicer');
    expect(beacon).toHaveBeenCalledWith('/api/files/f%201/clicks?action=slicer');
    http.verify();
  });

  it('se rabat sur fetch si sendBeacon refuse', () => {
    const fetchMock = vi.fn(() => Promise.resolve(new Response(null, { status: 204 })));
    vi.stubGlobal('navigator', { sendBeacon: () => false });
    vi.stubGlobal('fetch', fetchMock);
    setup('browser').api.recordClick('f1', 'download');
    expect(fetchMock).toHaveBeenCalledWith('/api/files/f1/clicks?action=download', {
      method: 'POST',
      keepalive: true,
    });
  });

  it('ne compte rien pendant le rendu serveur', () => {
    const beacon = vi.fn(() => true);
    vi.stubGlobal('navigator', { sendBeacon: beacon });
    setup('server').api.recordClick('f1', 'download');
    expect(beacon).not.toHaveBeenCalled();
  });
});

describe('ApiError', () => {
  it('distingue une pièce introuvable d’une pièce retirée', () => {
    expect(new ApiError(404, 'x').notFound).toBe(true);
    expect(new ApiError(410, 'x').gone).toBe(true);
    expect(new ApiError(410, 'x').notFound).toBe(false);
    expect(new ApiError(502, 'x').gone).toBe(false);
    expect(new ApiError(429, 'x').tooMany).toBe(true);
  });
});
