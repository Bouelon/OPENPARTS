import { describe, expect, it } from 'vitest';

import { safeReturn } from './return-path';

describe('safeReturn', () => {
  it('garde un chemin du site', () => {
    expect(safeReturn('/p/github.com/a/b?v=v1.0.0')).toBe('/p/github.com/a/b?v=v1.0.0');
  });

  it.each([null, '', 'https://evil.example', '//evil.example', '/\\evil.example', '/a\nb', `/${'x'.repeat(400)}`])(
    'refuse %j',
    (value) => {
      expect(safeReturn(value)).toBe('/');
    },
  );
});
