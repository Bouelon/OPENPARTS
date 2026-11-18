import { describe, expect, it } from 'vitest';

import { upstreamBadge } from './upstream';

describe('upstreamBadge', () => {
  it('ne signale rien pour un tag présent', () => {
    expect(upstreamBadge('present')).toBeNull();
  });

  it('signale un tag déplacé ou supprimé', () => {
    expect(upstreamBadge('moved')?.label).toBe('Tag déplacé');
    expect(upstreamBadge('removed')?.label).toBe('Tag supprimé');
    expect(upstreamBadge('removed')?.detail).toContain('conserve la source');
  });
});
