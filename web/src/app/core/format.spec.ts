import { formatBytes, formatDate, formatDuration, formatGrams, formatSize, formatVolume, plural } from './format';

describe('mises en forme', () => {
  it('formate les durées en heures et minutes', () => {
    expect(formatDuration(5384)).toBe('1 h 30 min');
    expect(formatDuration(1699)).toBe('28 min');
    expect(formatDuration(7200)).toBe('2 h');
    expect(formatDuration(3780)).toBe('1 h 03 min');
    expect(formatDuration(20)).toBe('moins d’une minute');
    expect(formatDuration(null)).toBeNull();
    expect(formatDuration(-1)).toBeNull();
  });

  it('formate le filament, les dimensions et le volume', () => {
    expect(formatGrams(17.18)).toBe('17,2 g');
    expect(formatGrams(undefined)).toBeNull();
    expect(formatSize([90, 35, 18])).toBe('90 × 35 × 18 mm');
    expect(formatSize([63.2, 94.4, 26.2])).toBe('63,2 × 94,4 × 26,2 mm');
    expect(formatSize([1, 2])).toBeNull();
    expect(formatVolume(29938.3)).toBe('29,9 cm³');
    expect(formatVolume(0)).toBeNull();
  });

  it('formate les tailles de fichier', () => {
    expect(formatBytes(684)).toBe('684 octets');
    expect(formatBytes(8727)).toBe('8,5 Ko');
    expect(formatBytes(5 * 1024 * 1024)).toBe('5 Mo');
  });

  it('formate les dates en français', () => {
    expect(formatDate('2026-11-17T20:38:35Z')).toBe('17 novembre 2026');
  });

  it('accorde le pluriel', () => {
    expect(plural(1, 'pièce')).toBe('1 pièce');
    expect(plural(3, 'pièce')).toBe('3 pièces');
    expect(plural(0, 'pièce')).toBe('0 pièce');
  });
});
