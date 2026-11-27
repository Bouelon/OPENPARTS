import { expect, expectAccessible, expectNoHorizontalScroll, test } from './fixtures';

const PAGES = [
  { path: '/mentions-legales', titre: 'Mentions légales', lien: 'Mentions légales' },
  { path: '/confidentialite', titre: 'Politique de confidentialité', lien: 'Confidentialité' },
  { path: '/conditions', titre: "Conditions d'utilisation", lien: "Conditions d'utilisation" },
];

test.describe('pages légales', () => {
  for (const { path, titre } of PAGES) {
    test(`${path} : rendu serveur, accessible, sans défilement horizontal`, async ({ page, request }) => {
      const response = await request.get(path);
      expect(response.status()).toBe(200);
      expect(await response.text()).toContain(`<title>${titre} · OpenParts</title>`);
      await page.goto(path);
      await expect(page.getByRole('heading', { level: 1 })).toHaveText(titre);
      await expectNoHorizontalScroll(page);
      await expectAccessible(page);
    });
  }

  test('liens du pied de page', async ({ page }) => {
    await page.goto('/');
    const pied = page.getByRole('contentinfo');
    for (const { path, titre, lien } of PAGES) {
      await pied.getByRole('link', { name: lien, exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${path}$`));
      await expect(page.getByRole('heading', { level: 1 })).toHaveText(titre);
    }
  });
});
