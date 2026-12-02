import { TestBed } from '@angular/core/testing';
import { vi } from 'vitest';

import { Api } from '../../core/api';

import { SlicerMenu } from './slicer-menu';

describe('SlicerMenu', () => {
  const recordClick = vi.fn();
  beforeEach(() => {
    recordClick.mockReset();
    TestBed.configureTestingModule({ providers: [{ provide: Api, useValue: { recordClick } }] });
  });

  it('propose un lien par trancheur et le téléchargement en repli', async () => {
    const fixture = TestBed.createComponent(SlicerMenu);
    const file = 'http://localhost:8080/api/files/1/cale-v1.0.0.3mf';
    fixture.componentRef.setInput('fileUrl', file);
    await fixture.whenStable();
    const root = fixture.nativeElement as HTMLElement;
    const links = [...root.querySelectorAll<HTMLAnchorElement>('.menu__item')];
    expect(links.map((a) => a.textContent?.trim())).toEqual(['PrusaSlicer', 'OrcaSlicer', 'Bambu Studio']);
    expect(links[1]?.getAttribute('href')).toBe(`orcaslicer://open?file=${encodeURIComponent(file)}`);
    expect(root.querySelector('.menu__note a')?.getAttribute('href')).toBe(file);
  });

  it('compte l’ouverture dans un trancheur et le téléchargement de repli', async () => {
    const fixture = TestBed.createComponent(SlicerMenu);
    fixture.componentRef.setInput('fileUrl', 'https://x.example/api/files/f1/a.3mf');
    fixture.componentRef.setInput('fileId', 'f1');
    await fixture.whenStable();
    const root = fixture.nativeElement as HTMLElement;
    const prevent = (event: Event) => event.preventDefault(); // pas de navigation dans le test
    root.addEventListener('click', prevent);
    root.querySelector<HTMLAnchorElement>('.menu__item')!.click();
    root.querySelector<HTMLAnchorElement>('.menu__note a')!.click();
    expect(recordClick.mock.calls).toEqual([
      ['f1', 'slicer'],
      ['f1', 'download'],
    ]);
  });

  it('se ferme avec Échap', async () => {
    const fixture = TestBed.createComponent(SlicerMenu);
    fixture.componentRef.setInput('fileUrl', 'https://x.example/a.3mf');
    await fixture.whenStable();
    const details = (fixture.nativeElement as HTMLElement).querySelector('details')!;
    details.open = true;
    details.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    expect(details.open).toBe(false);
  });
});
