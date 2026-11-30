import { test, expect } from '@playwright/test';

test('grid − / + changes the lines and labels and comes back', async ({ page }) => {
  await page.goto('/?fixture=1');
  await expect(page.getByTestId('tray-card-0')).toBeVisible();
  const svg = page.getByTestId('plot-svg').first();
  const labels = () => svg.locator('text.tick').allTextContents();
  const auto = await labels();
  await expect(page.getByTestId('grid-level')).toHaveText('auto');
  await expect(svg.locator('line.grid.minor')).toHaveCount(0);
  await page.getByTestId('grid-finer').click();
  await expect(page.getByTestId('grid-level')).toHaveText('fine');
  expect(await svg.locator('line.grid.minor').count()).toBeGreaterThan(0);
  await svg.dblclick();                                   // auto-fit keeps the level
  await expect(page.getByTestId('grid-level')).toHaveText('fine');
  await page.getByTestId('grid-coarser').click();
  await page.getByTestId('grid-coarser').click();
  await expect(page.getByTestId('grid-level')).toHaveText('coarse');
  await expect(page.getByTestId('grid-coarser')).toBeDisabled();
  expect((await labels()).length).toBeLessThanOrEqual(auto.length);
  await page.getByTestId('grid-level').click();
  await expect(page.getByTestId('grid-level')).toHaveText('auto');
  expect(await labels()).toEqual(auto);
  await page.getByTestId('zoom-expand').click();          // typed limits name their unit
  await expect(page.getByTestId('axis-popover')).toContainText('x (s)');
});
