import { expect, expectAccessible, expectNoHorizontalScroll, test } from './fixtures';

test.describe('page « Comment ça marche »', () => {
  test('rendu serveur, accessible, sans défilement horizontal', async ({ page, request }) => {
    const response = await request.get('/comment-ca-marche');
    expect(response.status()).toBe(200);
    expect(await response.text()).toContain('<title>Comment ça marche · OpenParts</title>');
    await page.goto('/comment-ca-marche');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Comment ça marche');
    await expectNoHorizontalScroll(page);
    await expectAccessible(page);
  });

  test('liens de l’en-tête et du pied de page', async ({ page }) => {
    await page.goto('/');
    await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('link', { name: 'Comment ça marche' }).click();
    await expect(page).toHaveURL(/\/comment-ca-marche$/);
    await page.goto('/');
    await page.getByRole('contentinfo').getByRole('link', { name: 'Comment ça marche · publier une pièce' }).click();
    await expect(page.getByRole('heading', { level: 2, name: 'Participer' })).toBeVisible();
  });
});
