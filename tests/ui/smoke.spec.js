// Димовий набір: перевіряє, що раннер, браузер і сторінка працюють.
// Служить еталоном структури для справжніх UI-сценаріїв 1С.
import { test, expect } from '@playwright/test';

test.describe('каркас UI-набору', () => {
  test('браузер стартує і рендерить сторінку', async ({ page }) => {
    await page.setContent('<h1>Перевірка</h1><p>Їжак Ґанок</p>');
    await expect(page.locator('h1')).toHaveText('Перевірка');
    await expect(page.locator('p')).toContainText('Ґанок');
  });

  test('кирилиця у назві тайтлу не ламається', async ({ page }) => {
    await page.setContent('<title>Звіт · Залишки</title><body>готово</body>');
    await expect(page).toHaveTitle('Звіт · Залишки');
  });
});

test.describe('веб-клієнт 1С', () => {
  test.skip(!process.env.ONEC_URL, 'ONEC_URL не задано — живий сценарій пропущено');

  test('сторінка веб-клієнта відкривається', async ({ page }) => {
    const response = await page.goto(process.env.ONEC_URL, { waitUntil: 'domcontentloaded' });
    expect(response, 'немає відповіді від веб-сервера').not.toBeNull();
    expect(response.status(), `HTTP ${response.status()}`).toBeLessThan(500);
    await expect(page.locator('body')).toBeVisible();
  });
});
