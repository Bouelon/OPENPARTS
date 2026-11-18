import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { PLATFORM_ID } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import type { ManageOut } from '../../api/generated';
import { API_BASE_URL } from '../../core/site-config';
import { ManagePanel } from './manage-panel';

const SLUG = 'github.com/atelier/cale';
const MANAGE = `/api/pieces/by-slug/${SLUG}/gestion`;
const ACCOUNT = { login: 'camille', name: null, avatar_url: null, profile_url: null, provider: 'GitHub' };
const PROVIDERS = { enabled: true, providers: [{ id: 'github', name: 'GitHub', host: 'github.com' }] };

function state(overrides: Partial<ManageOut> = {}): ManageOut {
  return {
    piece_id: '00000000-0000-0000-0000-000000000001',
    manages: false,
    claim: null,
    providers: PROVIDERS.providers,
    hidden: false,
    hidden_by_manager: false,
    ...overrides,
  };
}

async function setup(me: typeof ACCOUNT | null) {
  TestBed.configureTestingModule({
    providers: [
      provideHttpClient(),
      provideHttpClientTesting(),
      provideRouter([]),
      { provide: API_BASE_URL, useValue: '/api' },
      { provide: PLATFORM_ID, useValue: 'browser' },
    ],
  });
  const fixture = TestBed.createComponent(ManagePanel);
  fixture.componentRef.setInput('slug', SLUG);
  fixture.componentRef.setInput('hookUrl', 'https://o.example/api/hooks/github.com/atelier/cale');
  const http = TestBed.inject(HttpTestingController);
  http.expectOne('/api/auth/providers').flush(PROVIDERS);
  http.expectOne('/api/auth/me').flush({ account: me });
  await fixture.whenStable();
  return { fixture, http, root: fixture.nativeElement as HTMLElement };
}

describe('ManagePanel', () => {
  it('invite à se connecter et montre le webhook', async () => {
    const { root, http } = await setup(null);
    expect(root.querySelector('.manage__code')?.textContent).toContain('/api/hooks/github.com/atelier/cale');
    const link = [...root.querySelectorAll('a')].find((a) => a.textContent?.includes('Se connecter'));
    expect(link?.getAttribute('href')).toContain('/connexion?retour=');
    http.verify();
  });

  it('propose la preuve par la forge et par un tag', async () => {
    const { root, http, fixture } = await setup(ACCOUNT);
    http.expectOne(MANAGE).flush(state());
    await fixture.whenStable();
    const forge = [...root.querySelectorAll('a')].find((a) => a.textContent?.includes('Vérifier avec GitHub'));
    const href = forge?.getAttribute('href') ?? '';
    expect(href).toContain('/api/auth/login/github?');
    expect(href).toContain(`claim=${encodeURIComponent(SLUG)}`);

    const start = [...root.querySelectorAll('button')].find((b) => b.textContent?.includes('Obtenir un tag'));
    start!.click();
    const post = http.expectOne(`${MANAGE}/tag`);
    expect(post.request.method).toBe('POST');
    post.flush({ method: 'tag', verified: false, tag: 'openparts-verify-abc', expires_at: '2026-11-25T12:00:00Z' });
    http
      .expectOne(MANAGE)
      .flush(state({ claim: { method: 'tag', verified: false, tag: 'openparts-verify-abc', expires_at: '2026-11-25T12:00:00Z' } }));
    await fixture.whenStable();
    expect(root.querySelector('pre.manage__code')?.textContent).toContain('git push origin openparts-verify-abc');
    http.verify();
  });

  it('permet au gestionnaire de relire et de retirer la pièce', async () => {
    const { root, http, fixture } = await setup(ACCOUNT);
    http.expectOne(MANAGE).flush(state({ manages: true }));
    await fixture.whenStable();
    expect(root.textContent).toContain('Vous gérez cette pièce.');

    [...root.querySelectorAll('button')].find((b) => b.textContent?.includes('Relire'))!.click();
    http.expectOne(`${MANAGE}/relecture`).flush({ status: 'queued', job_id: '1' });
    await fixture.whenStable();
    expect(root.querySelector('.manage__message')?.textContent).toContain('Relecture demandée');

    const textarea = root.querySelector('textarea')!;
    textarea.value = '';
    root.querySelector('form')!.dispatchEvent(new Event('submit'));
    http.expectNone(`${MANAGE}/retrait`); // raison obligatoire
    http.verify();
  });
});
