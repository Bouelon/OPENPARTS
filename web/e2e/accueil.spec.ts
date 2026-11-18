import { CALE, expect, expectAccessible, expectNoHorizontalScroll, test } from './fixtures';

test.describe('accueil', () => {
  test('le rendu serveur contient le catalogue (référencement, sans JavaScript)', async ({ request }) => {
    const response = await request.get('/');
    expect(response.status()).toBe(200);
    const html = await response.text();
    expect(html).toContain('<title>OpenParts</title>');
    expect(html).toContain('Trouvez une pièce à imprimer');
    expect(html).toMatch(/<meta name="description" content="Catalogue open source/);
    for (const name of ['Cale de porte', 'Crochet mural à visser', 'Boîte paramétrique avec couvercle']) {
      expect(html).toContain(name);
    }
  });

  test('chercher depuis l’accueil', async ({ page, consoleErrors }) => {
    await page.goto('/');
    await page.getByRole('searchbox', { name: 'Rechercher une pièce' }).fill('crochet');
    await page.getByRole('button', { name: 'Rechercher' }).click();
    await expect(page).toHaveURL(/\/recherche\?q=crochet$/);
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Résultats pour « crochet »');
    await expect(page.getByRole('link', { name: 'Crochet mural à visser' })).toBeVisible();
    expect(consoleErrors).toEqual([]);
  });

  test('filtre rapide par matière et ouverture d’une fiche', async ({ page }) => {
    await page.goto('/');
    await page.getByRole('link', { name: /^PETG\s+\d+$/ }).click();
    await expect(page).toHaveURL(/matiere=PETG/);
    await page.getByRole('link', { name: 'Cale de porte' }).click();
    await expect(page).toHaveURL(new RegExp(`${CALE}$`));
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Cale de porte');
  });

  test('accessible et sans défilement horizontal', async ({ page }) => {
    await page.goto('/');
    await expectNoHorizontalScroll(page);
    await expectAccessible(page);
  });

  test('lien d’évitement vers le contenu', async ({ page, browserName }, testInfo) => {
    test.skip(testInfo.project.name === 'telephone', 'navigation au clavier testée sur ordinateur');
    void browserName;
    await page.goto('/');
    await page.keyboard.press('Tab');
    const skip = page.getByRole('link', { name: 'Aller au contenu' });
    await expect(skip).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page).toHaveURL(/#contenu$/);
  });
});
