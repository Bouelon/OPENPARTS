import { BOITE, expect, expectAccessible, expectNoHorizontalScroll, test } from './fixtures';

test.describe('personnaliser une pièce', () => {
  test('régler, générer, télécharger une variante', async ({ page, request, consoleErrors }) => {
    test.setTimeout(180_000);
    await page.goto(BOITE);
    const section = page.getByRole('region', { name: 'Paramètres' });
    await expect(section.getByRole('heading', { name: 'Personnaliser cette pièce' })).toBeAttached();

    // Valeur hors limites : signalée, envoi bloqué.
    const hauteur = section.locator('#parametre-hauteur');
    await hauteur.fill('500');
    await expect(section.getByText('au plus 80')).toBeVisible();
    const generate = section.getByRole('button', { name: 'Générer cette variante' });
    await expect(generate).toBeDisabled();

    await hauteur.fill('40');
    await section.locator('#parametre-texte').fill('OUTILS');
    await generate.click();

    // Construite dans le bac à sable (ou servie depuis le cache), puis proposée.
    const download = section.getByRole('link', { name: 'Télécharger le 3MF' });
    await expect(download).toBeVisible({ timeout: 150_000 });
    const href = await download.evaluate((a) => (a as HTMLAnchorElement).href);
    expect(href).toMatch(/\/api\/files\/[0-9a-f-]+\/boite-parametrique-v1\.0\.0-[0-9a-f]{8}\.3mf$/);
    const file = await request.get(href);
    expect(file.status()).toBe(200);
    expect((await file.body()).subarray(0, 2).toString()).toBe('PK'); // archive 3MF
    await expect(section.locator('.facts')).toContainText('mm', { timeout: 150_000 });
    await expect(section.locator('.facts')).toContainText('Temps estimé');
    expect(consoleErrors).toEqual([]);
  });

  test('accessible et sans défilement horizontal', async ({ page }) => {
    await page.goto(BOITE);
    await page.locator('.customizer').scrollIntoViewIfNeeded();
    await expectNoHorizontalScroll(page);
    await expectAccessible(page);
  });
});
