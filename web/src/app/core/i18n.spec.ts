import { describe, expect, it } from 'vitest';

import {
  DEFAULT_LANGUAGE,
  LANGUAGES,
  languageOf,
  localizedPath,
  stripLanguagePrefix,
  translatedDescription,
  translatedName,
} from './i18n';

const fr = DEFAULT_LANGUAGE;
const en = languageOf('en');

describe('languageOf', () => {
  it('reconnaît les codes, avec ou sans région', () => {
    expect(languageOf('en')).toBe(en);
    expect(languageOf('en-GB')).toBe(en);
    expect(languageOf('FR')).toBe(fr);
  });

  it('retombe sur la langue source pour un code inconnu ou absent', () => {
    expect(languageOf('de')).toBe(DEFAULT_LANGUAGE);
    expect(languageOf(undefined)).toBe(DEFAULT_LANGUAGE);
    expect(DEFAULT_LANGUAGE.code).toBe('fr');
  });
});

describe('localizedPath', () => {
  it('laisse les chemins français à la racine', () => {
    expect(localizedPath('/', fr)).toBe('/');
    expect(localizedPath('/recherche?q=cale', fr)).toBe('/recherche?q=cale');
  });

  it('préfixe les chemins anglais', () => {
    expect(localizedPath('/', en)).toBe('/en/');
    expect(localizedPath('/p/codeberg.org/openparts/tasse', en)).toBe('/en/p/codeberg.org/openparts/tasse');
    expect(localizedPath('recherche', en)).toBe('/en/recherche');
  });
});

describe('stripLanguagePrefix', () => {
  it('retire le préfixe anglais', () => {
    expect(stripLanguagePrefix('/en')).toBe('/');
    expect(stripLanguagePrefix('/en/')).toBe('/');
    expect(stripLanguagePrefix('/en/recherche?q=x')).toBe('/recherche?q=x');
    expect(stripLanguagePrefix('/en?q=x')).toBe('/?q=x');
  });

  it('ne touche pas aux chemins sans préfixe, ni aux faux préfixes', () => {
    expect(stripLanguagePrefix('/recherche')).toBe('/recherche');
    expect(stripLanguagePrefix('/entretien')).toBe('/entretien');
  });

  it('est l’inverse de localizedPath', () => {
    for (const path of ['/', '/recherche?q=a', '/p/a/b/c']) {
      for (const language of LANGUAGES) {
        expect(stripLanguagePrefix(localizedPath(path, language))).toBe(path);
      }
    }
  });
});

describe('translatedName / translatedDescription', () => {
  const piece = {
    name: 'Cale de porte',
    description: 'Une cale.',
    translations: { en: { name: 'Door wedge', description: null }, de: { name: null, description: 'Ein Keil.' } },
  };

  it('prend la traduction de la langue quand elle existe', () => {
    expect(translatedName(piece, en)).toBe('Door wedge');
    expect(translatedDescription(piece, { ...en, code: 'de' })).toBe('Ein Keil.');
  });

  it('retombe sur le texte d’origine pour un champ non traduit ou une langue absente', () => {
    expect(translatedDescription(piece, en)).toBe('Une cale.');
    expect(translatedName(piece, fr)).toBe('Cale de porte');
    expect(translatedName({ name: 'Boîte', description: 'x' }, en)).toBe('Boîte');
    expect(translatedName({ name: null, description: null }, en)).toBeNull();
  });
});
