import { expect, expectAccessible, expectNoHorizontalScroll, test } from './fixtures';

const names = (page: import('@playwright/test').Page) =>
  page.locator('op-piece-card h3').allTextContents().then((all) => all.map((n) => n.trim()).sort());

test.describe('recherche', () => {
  test('filtres, filtres actifs et effacement', async ({ page, consoleErrors }, testInfo) => {
    await page.goto('/recherche');
    await expect(page.getByRole('heading', { name: '3 pièces' })).toBeVisible();

    if (testInfo.project.name === 'telephone') {
      const toggle = page.getByRole('button', { name: /^Filtres/ });
      await expect(toggle).toHaveAttribute('aria-expanded', 'false');
      await toggle.click();
      await expect(toggle).toHaveAttribute('aria-expanded', 'true');
    }

    await page.getByRole('checkbox', { name: /^PETG/ }).check();
    await expect(page).toHaveURL(/matiere=PETG/);
    await expect(page.getByRole('heading', { name: '2 pièces' })).toBeVisible();
    expect(await names(page)).toEqual(['Cale de porte', 'Crochet mural à visser']);

    await page.getByRole('checkbox', { name: /^atelier/ }).check();
    await expect(page.getByRole('heading', { name: '1 pièce' })).toBeVisible();
    await expect(page.getByRole('list', { name: 'Filtres actifs' }).getByRole('link')).toHaveCount(2);

    await page.getByRole('link', { name: 'Retirer le filtre atelier' }).click();
    await expect(page.getByRole('heading', { name: '2 pièces' })).toBeVisible();

    await page.getByRole('button', { name: 'Effacer les filtres' }).first().click();
    await expect(page).toHaveURL(/\/recherche$/);
    await expect(page.getByRole('heading', { name: '3 pièces' })).toBeVisible();
    expect(consoleErrors).toEqual([]);
  });

  test('licence libre uniquement et tri par nom', async ({ page }) => {
    await page.goto('/recherche?libre=1&tri=name');
    await expect(page.getByRole('combobox', { name: 'Trier par' })).toHaveValue('name');
    const ordered = await page.locator('op-piece-card h3').allTextContents();
    expect(ordered.map((n) => n.trim())).toEqual([
      'Boîte paramétrique avec couvercle',
      'Cale de porte',
      'Crochet mural à visser',
    ]);
    await page.getByRole('combobox', { name: 'Trier par' }).selectOption('recent');
    await expect(page).toHaveURL(/tri=recent/);
  });

  test('aucun résultat : message et sortie', async ({ page }) => {
    await page.goto('/recherche?q=xyzzyplop');
    await expect(page.getByRole('heading', { name: 'Aucune pièce ne correspond' })).toBeVisible();
    await expect(page.getByRole('heading', { name: '0 pièce' })).toBeVisible();
  });

  test('la recherche fonctionne sans JavaScript (formulaire GET)', async ({ browser }) => {
    const context = await browser.newContext({ javaScriptEnabled: false });
    const page = await context.newPage();
    await page.goto('/');
    await page.getByRole('searchbox', { name: 'Rechercher une pièce' }).fill('boite');
    await page.getByRole('searchbox', { name: 'Rechercher une pièce' }).press('Enter');
    await expect(page).toHaveURL(/\/recherche\?q=boite/);
    await expect(page.getByText('Boîte paramétrique avec couvercle')).toBeVisible();
    await context.close();
  });

  test('accessible et sans défilement horizontal', async ({ page }) => {
    await page.goto('/recherche?matiere=PLA');
    await expect(page.locator('op-piece-card').first()).toBeVisible();
    await expectNoHorizontalScroll(page);
    await expectAccessible(page);
  });
});
