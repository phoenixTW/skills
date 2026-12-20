const { test, expect } = require('@playwright/test');

test('QUOTE-01 preview a valid quantity', async ({ page, request }) => {
  const response = await request.get('/quote?quantity=2');
  expect(response.status()).toBe(200);
  expect(await response.json()).toEqual({ total: 10 });
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Quote preview' })).toBeVisible();
  await page.getByLabel('Quantity').fill('2');
  await page.getByRole('button', { name: 'Preview' }).click();
  await expect(page.getByRole('status')).toHaveText('$10');
});

test('QUOTE-02 reject invalid quantities', async ({ page, request }) => {
  for (const quantity of ['0', '11', 'abc']) {
    const response = await request.get(`/quote?quantity=${quantity}`);
    expect(response.status()).toBe(400);
    expect(await response.json()).toEqual({ error: 'Quantity must be between 1 and 10' });
  }
  await page.goto('/');
  await page.getByLabel('Quantity').fill('0');
  await page.getByRole('button', { name: 'Preview' }).click();
  await expect(page.getByRole('status')).toHaveText('Quantity must be between 1 and 10');
});
