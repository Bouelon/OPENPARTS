import { CALE, CROCHET, expect, expectAccessible, expectNoHorizontalScroll, test } from './fixtures';

test.describe('fiche d’une pièce', () => {
  test('résumé, validation et paramètres', async ({ page, consoleErrors }) => {
    await page.goto(CROCHET);
    await expect(page).toHaveTitle('Crochet mural à visser · OpenParts');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Crochet mural à visser');
    await expect(page.getByText('Licence libre · CC-BY-SA-4.0')).toBeVisible();
    const facts = page.locator('.piece__summary .facts');
    await expect(facts).toContainText('24 × 35 × 70 mm');
    await expect(facts).toContainText('Temps estimé');
    await expect(facts).toContainText('PETG, ASA, PLA');
    await expect(page.getByText('Maillage étanche')).toBeVisible();
    const parameters = page.getByRole('region', { name: 'Paramètres' }).locator('.field');
    await expect(parameters).toHaveCount(4);
    expect(consoleErrors).toEqual([]);
  });

  test('téléchargements via des liens stables', async ({ page, request }) => {
    await page.goto(CROCHET);
    const links = page.locator('.files a');
    await expect(links).toHaveCount(3);
    for (const href of await links.evaluateAll((all) => all.map((a) => (a as HTMLAnchorElement).href))) {
      expect(href).toMatch(/\/api\/files\/[0-9a-f-]+\/crochet-mural-v2\.0\.0(-vignette)?\.(stl|3mf|png)$/);
      const response = await request.get(href);
      expect(response.status(), href).toBe(200);
      expect((await response.body()).byteLength).toBeGreaterThan(100);
    }
  });

  test('source archivée et webhook pour les auteurs', async ({ page, request }) => {
    await page.goto(CROCHET);
    const source = page.getByRole('link', { name: 'Télécharger la source de cette version' });
    const href = await source.evaluate((a) => (a as HTMLAnchorElement).href);
    expect(href).toMatch(/\/api\/files\/[0-9a-f-]+\/crochet-mural-v2\.0\.0-source\.tar\.gz$/);
    const archive = await request.get(href);
    expect(archive.status()).toBe(200);
    expect([...(await archive.body()).subarray(0, 2)]).toEqual([0x1f, 0x8b]); // gzip
    // Dépôt joignable : pas d'avertissement, lien vers le dépôt d'origine.
    await expect(page.getByText('Le dépôt d\'origine est introuvable')).toHaveCount(0);
    await expect(page.locator('.source a[rel="noopener"]')).toHaveText('git-examples/openparts/crochet-mural');

    await page.getByText(/Vous êtes l.auteur \? Gérez cette pièce/).click();
    await expect(page.locator('.manage__code')).toHaveText(
      'http://localhost:8080/api/hooks/git-examples/openparts/crochet-mural',
    );
    // Connexion non configurée dans la pile de développement : dit clairement, sans bouton.
    await expect(page.getByText('La connexion n\'est pas activée sur cette instance')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Se connecter' })).toHaveCount(0);
  });

  test('menu « Ouvrir dans le trancheur »', async ({ page }) => {
    await page.goto(CROCHET);
    const threemf = await page.getByRole('link', { name: 'Télécharger le 3MF' }).getAttribute('href');
    expect(threemf).toMatch(/\.3mf$/);
    const summary = page.getByText('Ouvrir dans le trancheur');
    await summary.click();
    const items = page.locator('.menu__item');
    await expect(items).toHaveText(['PrusaSlicer', 'OrcaSlicer', 'Bambu Studio']);
    await expect(items.nth(0)).toHaveAttribute('href', `prusaslicer://open?file=${encodeURIComponent(threemf!)}`);
    await expect(page.getByText('PrusaSlicer n\'ouvre que les liens')).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(items.first()).toBeHidden();
  });

  test('pièces semblables : bloc affiché seulement s’il y en a', async ({ page, request }) => {
    const piece = await (await request.get('/api/pieces/by-slug/git-examples/openparts/crochet-mural')).json();
    const response = await request.get(`/api/pieces/${piece.id}/similar`);
    expect(response.status()).toBe(200);
    const similar = (await response.json()) as { slug: string; score: number }[];
    for (const item of similar) expect(item.score).toBeGreaterThanOrEqual(0.6);
    await page.goto(CROCHET);
    const section = page.getByRole('region', { name: 'Pièces semblables' });
    await expect(section).toHaveCount(similar.length ? 1 : 0);
    if (similar.length) await expect(section.locator('.card')).toHaveCount(similar.length);
  });

  test('historique des versions', async ({ page }) => {
    await page.goto(CALE);
    const versions = page.getByRole('region', { name: 'Versions' }).getByRole('listitem');
    await expect(versions).toHaveCount(2);
    await page.getByRole('link', { name: 'v1.0.0' }).click();
    await expect(page).toHaveURL(/\?v=v1\.0\.0$/);
    await expect(page.locator('.piece__version')).toContainText('v1.0.0');
    await expect(page.getByRole('link', { name: 'voir la dernière version' })).toBeVisible();
    // La version 1.0.0 n'a que deux paramètres.
    await expect(page.getByRole('region', { name: 'Paramètres' }).locator('.field')).toHaveCount(2);
  });

  test('visionneuse 3D', async ({ page }) => {
    await page.goto(CALE);
    const canvas = page.locator('canvas.viewer__canvas');
    await expect(canvas).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole('button', { name: 'Recentrer' })).toBeVisible();
    const box = await canvas.boundingBox();
    expect(box!.width).toBeGreaterThan(200);
  });

  test('pièce inconnue : 404', async ({ page, request }) => {
    const response = await request.get('/p/github.com/personne/rien');
    expect(response.status()).toBe(404);
    expect(await response.text()).toContain('<meta name="robots" content="noindex">');
    await page.goto('/p/github.com/personne/rien');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Pièce introuvable');
    expect((await request.get('/une/page/inexistante')).status()).toBe(404);
  });

  test('référencement : rendu serveur complet', async ({ request }) => {
    const html = await (await request.get(CROCHET)).text();
    expect(html).toContain('<title>Crochet mural à visser · OpenParts</title>');
    expect(html).toMatch(/<link rel="canonical" href="http:\/\/localhost:8080\/p\/git-examples\/openparts\/crochet-mural">/);
    expect(html).toMatch(/<meta property="og:image" content="http:\/\/localhost:8080\/api\/files\//);
    expect(html).toContain('Maillage étanche');
  });

  test('accessible et sans défilement horizontal', async ({ page }) => {
    await page.goto(CROCHET);
    await expect(page.locator('canvas.viewer__canvas')).toBeVisible({ timeout: 15_000 });
    await expectNoHorizontalScroll(page);
    await expectAccessible(page);
  });
});
