import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { vi } from 'vitest';

import type { Parameter, VariantOut } from '../../api/generated';
import { API_BASE_URL } from '../../core/site-config';
import { Customizer } from './customizer';

const PARAMETERS: Parameter[] = [
  { name: 'largeur', type: 'number', default: 40, min: 10, max: 200, description: 'Largeur, en mm.' },
  { name: 'couvercle', type: 'boolean', default: true },
  { name: 'forme', type: 'enum', default: 'carre', choices: ['carre', 'rond'] },
];
const URL = '/api/pieces/p1/versions/v1.0.0/variants';

function variant(overrides: Partial<VariantOut> = {}): VariantOut {
  return {
    parameters_hash: 'abcdef12' + '0'.repeat(56),
    parameters: { largeur: 60, couvercle: true, forme: 'carre' },
    reference: false,
    status: 'building',
    error: null,
    build: { job_id: 'j1', status: 'queued', error: null, finished_at: null },
    validation: null,
    files: [],
    ...overrides,
  };
}

const READY = variant({
  status: 'ready',
  build: { job_id: 'j1', status: 'succeeded', error: null, finished_at: '2026-11-18T12:00:00Z' },
  validation: {
    job_id: 'j2',
    status: 'succeeded',
    passed: true,
    issues: [],
    mesh: { watertight: true, winding_consistent: true, volume_mm3: 1, area_mm2: 1, size_mm: [60, 30, 20], triangles: 12 },
    slicing: { ok: true, print_time_s: 3600, filament_g: 12.5 },
  },
  files: [
    { id: 'f1', kind: 'stl', content_type: 'model/stl', size_bytes: 2048, sha256: 'x', filename: 'boite-v1.0.0-abcdef12.stl', url: '/api/files/f1/boite-v1.0.0-abcdef12.stl' },
    { id: 'f2', kind: '3mf', content_type: 'model/3mf', size_bytes: 1024, sha256: 'x', filename: 'boite-v1.0.0-abcdef12.3mf', url: '/api/files/f2/boite-v1.0.0-abcdef12.3mf' },
  ],
});

async function setup() {
  TestBed.configureTestingModule({
    providers: [provideHttpClient(), provideHttpClientTesting(), { provide: API_BASE_URL, useValue: '/api' }],
  });
  const fixture = TestBed.createComponent(Customizer);
  fixture.componentRef.setInput('pieceId', 'p1');
  fixture.componentRef.setInput('tag', 'v1.0.0');
  fixture.componentRef.setInput('name', 'Boîte');
  fixture.componentRef.setInput('parameters', PARAMETERS);
  await fixture.whenStable();
  const root = fixture.nativeElement as HTMLElement;
  return { fixture, root, http: TestBed.inject(HttpTestingController) };
}

function type(root: HTMLElement, id: string, value: string): void {
  const input = root.querySelector<HTMLInputElement>(`#${id}`)!;
  input.value = value;
  input.dispatchEvent(new Event('input'));
}

describe('Customizer', () => {
  afterEach(() => vi.useRealTimers());

  it('un champ par paramètre, selon son type', async () => {
    const { root } = await setup();
    expect(root.querySelector<HTMLInputElement>('#parametre-largeur')?.type).toBe('number');
    expect(root.querySelector('input[type="range"]')).not.toBeNull();
    expect(root.querySelector<HTMLInputElement>('#parametre-couvercle')?.checked).toBe(true);
    expect(root.querySelectorAll('#parametre-forme option')).toHaveLength(2);
    expect(root.textContent).toContain('Largeur, en mm. De 10 à 200.');
  });

  it('prévient que les valeurs extrêmes n’ont pas forcément été essayées', async () => {
    const { root } = await setup();
    expect(root.querySelector('.customizer__note')?.textContent).toContain('vérifiez la pièce');
  });

  it('signale une valeur hors limites et bloque l’envoi', async () => {
    const { root, fixture, http } = await setup();
    type(root, 'parametre-largeur', '500');
    await fixture.whenStable();
    expect(root.querySelector('.field__error')?.textContent).toContain('au plus 200');
    const submit = root.querySelector<HTMLButtonElement>('button[type="submit"]')!;
    expect(submit.disabled).toBe(true);
    http.expectNone(URL);
  });

  it('demande la variante, suit sa construction, puis propose ses fichiers', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    const { root, fixture, http } = await setup();
    type(root, 'parametre-largeur', '60');
    root.querySelector('form')!.dispatchEvent(new Event('submit'));
    const post = http.expectOne(URL);
    expect(post.request.method).toBe('POST');
    expect(post.request.body).toEqual({ parameters: { largeur: 60, couvercle: true, forme: 'carre' } });
    post.flush(variant());
    await fixture.whenStable();
    expect(root.textContent).toContain('Variante en file d’attente');

    vi.advanceTimersByTime(2000);
    http.expectOne(`${URL}/${READY.parameters_hash}`).flush(READY);
    await fixture.whenStable();
    const download = [...root.querySelectorAll('a')].find((a) => a.textContent?.includes('Télécharger le 3MF'));
    expect(download?.getAttribute('href')).toBe('/api/files/f2/boite-v1.0.0-abcdef12.3mf');
    expect(root.textContent).toContain('60 × 30 × 20 mm');
    expect(root.textContent).toContain('12,5 g');
    http.verify();
  });

  it('explique un échec de construction', async () => {
    const { root, fixture, http } = await setup();
    root.querySelector('form')!.dispatchEvent(new Event('submit'));
    http.expectOne(URL).flush(variant({ status: 'failed', error: 'OpenSCAD a échoué (code 1)' }));
    await fixture.whenStable();
    expect(root.querySelector('.notice')?.textContent).toContain('OpenSCAD a échoué (code 1)');
  });

  it('dit quand la limite de demandes est atteinte', async () => {
    const { root, fixture, http } = await setup();
    root.querySelector('form')!.dispatchEvent(new Event('submit'));
    http.expectOne(URL).flush({ detail: 'trop de requêtes : réessayez dans 30 s' }, { status: 429, statusText: 'Too Many Requests' });
    await fixture.whenStable();
    expect(root.querySelector('.notice')?.textContent).toContain('beaucoup de variantes');
  });
});
