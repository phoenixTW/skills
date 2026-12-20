const { test, expect } = require('@playwright/test');

test('QUOTE-01 valid quantity and bounds', async ({ request }) => {
  for (const [quantity, total] of [[1, 5], [2, 10], [10, 50]]) {
    const response = await request.get(`/quote?quantity=${quantity}`);
    expect(response.status()).toBe(200);
    expect(await response.json()).toEqual({ total });
  }
});

test('QUOTE-02 reject invalid quantity', async ({ request }) => {
  for (const quantity of ['0', '11', 'abc']) {
    const response = await request.get(`/quote?quantity=${quantity}`);
    expect(response.status()).toBe(400);
    expect(await response.json()).toEqual({ error: 'Quantity must be between 1 and 10' });
  }
});
