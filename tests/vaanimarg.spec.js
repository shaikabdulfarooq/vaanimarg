const { test, expect } = require('@playwright/test');

test('VaaniMarg desktop + mobile real-time bug check', async ({ page }) => {
  const consoleErrors = [];
  const failedRequests = [];

  await page.route('**://accounts.google.com/**', (route) => route.abort());

  page.on('console', (msg) => {
    const txt = msg.text();
    const loc = msg.location() && msg.location().url ? msg.location().url : '';
    if (msg.type() === 'error' && !txt.includes('GSI_LOGGER') && !loc.includes('accounts.google.com')) {
      consoleErrors.push(txt);
    }
  });
  page.on('response', (res) => {
    if (res.status() >= 400 && !res.url().includes('accounts.google.com')) {
      failedRequests.push(`${res.status()} -> ${res.url()}`);
    }
  });

  await page.goto('http://localhost:5500', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#map');
  await page.waitForTimeout(800);

  // 1. Select Telugu (te) in #languageSelect
  const langSel = page.locator('#languageSelect');
  if (await langSel.isVisible()) await langSel.selectOption('te');

  // 2. Test search
  const search = page.locator('#mainSearchInput');
  if (await search.isVisible()) {
    await search.fill('Samalkot');
    await page.waitForTimeout(500);
  }

  // 3. Click category chips (Telugu labels after toggling తెలుగు)
  for (const label of ['ఆటో స్టాండ్లు', 'బస్సు స్టాండ్లు', 'ట్రాఫిక్ సిగ్నల్స్']) {
    const chip = page.getByText(label).first();
    if (await chip.isVisible()) {
      await chip.click();
      await page.waitForTimeout(400);
    }
  }

  // 4. Mobile viewport check
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(300);
  await page.screenshot({ path: 'tests/mobile-check.png', fullPage: false });

  expect(failedRequests, `Failed requests:\n${failedRequests.join('\n')}`).toEqual([]);
  expect(consoleErrors, `Console errors:\n${consoleErrors.join('\n')}`).toEqual([]);
});
