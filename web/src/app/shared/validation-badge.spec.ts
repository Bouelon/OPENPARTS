import { TestBed } from '@angular/core/testing';

import { ValidationBadge } from './validation-badge';

describe('ValidationBadge', () => {
  it.each([
    [true, 'Validée', 'badge--success'],
    [false, 'À vérifier', 'badge--warning'],
    [null, 'Non validée', 'badge--neutral'],
  ])('affiche le verdict %s', async (validated, label, tone) => {
    const fixture = TestBed.createComponent(ValidationBadge);
    fixture.componentRef.setInput('validated', validated);
    await fixture.whenStable();
    const badge = (fixture.nativeElement as HTMLElement).querySelector('.badge');
    expect(badge?.textContent?.trim()).toBe(label);
    expect(badge?.classList).toContain(tone);
  });
});
