import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';

/** Absolute path to a checked-in fixture under webui/tests/fixtures. */
function fixturePath(name: string): string {
  return fileURLToPath(new URL(`../tests/fixtures/${name}`, import.meta.url));
}

/** Click Load Data and answer the fallback file chooser with `path`. */
async function loadViaFallback(page: Page, path: string): Promise<void> {
  const chooserPromise = page.waitForEvent('filechooser');
  await page.getByRole('button', { name: 'Load Data' }).click();
  const chooser = await chooserPromise;
  await chooser.setFiles(path);
}

const CHARTS = ['mobility', 'eta', 'm', 'spacing', 'mass'] as const;

function stageButtons(page: Page) {
  return page.getByRole('navigation', { name: 'stages' }).getByRole('button');
}

test('the Overlap stage is hidden without ?overlap=1 and follows Fit with it', async ({ page }) => {
  await page.goto('/');
  await expect(stageButtons(page).first()).toBeVisible();
  await expect(stageButtons(page).filter({ hasText: 'Overlap' })).toHaveCount(0);

  await page.goto('/?overlap=1');
  await expect(stageButtons(page).first()).toBeVisible();
  const names = (await stageButtons(page).allInnerTexts()).map((t) => t.trim());
  const fit = names.findIndex((t) => t.includes('Fit'));
  const ov = names.findIndex((t) => t.includes('Overlap'));
  expect(fit).toBeGreaterThanOrEqual(0);
  expect(ov).toBe(fit + 1);
});

test.describe('@engine', () => {
  test.setTimeout(240_000);

  test('point FRF fixture → Calc → five charts, bands, readout; transfer kind drops the mass', async ({ page }) => {
    await page.goto('/?overlap=1');
    await loadViaFallback(page, fixturePath('overlap_point.dvma'));
    await expect(page.getByTestId('tray-card-0')).toBeVisible();

    const stage = stageButtons(page).filter({ hasText: 'Overlap' });
    await expect(stage).toBeEnabled();
    await stage.click();

    await page.getByTestId('overlap-calc').click();
    for (const id of CHARTS) {
      await expect(page.getByTestId(`overlap-chart-${id}`)).toBeVisible({ timeout: 200_000 });
    }

    const bands = page.getByTestId('overlap-band');
    await expect(bands.first()).toBeAttached();
    const regimes = await bands.evaluateAll((els) => els.map((e) => e.getAttribute('data-regime')));
    expect(regimes.some((r) => r === 'statistical' || r === 'undecided')).toBe(true);
    expect(regimes).toContain('separate');

    // Click a band that is neither empty nor noise.
    const target = page.locator(
      '[data-testid="overlap-band"][data-regime="separate"], [data-testid="overlap-band"][data-regime="statistical"], [data-testid="overlap-band"][data-regime="undecided"]');
    await target.first().click({ force: true });
    const readout = page.getByTestId('overlap-readout');
    await expect(readout).toContainText('Hz');
    await expect(readout).toContainText(/statistical|undecided|separate peaks|under-resolved/);

    // Kind -> transfer recomputes live; a transfer line has no mass.
    await page.getByTestId('overlap-kind').selectOption('transfer');
    await expect(page.getByTestId('overlap-chart-note-mass')).toContainText('not a point FRF', { timeout: 60_000 });
  });

  test('timing: Calc wall time on OVERLAP_TIMING_FIXTURE', async ({ page }) => {
    const file = process.env.OVERLAP_TIMING_FIXTURE;
    test.skip(!file, 'set OVERLAP_TIMING_FIXTURE to a .dvma file to measure');

    await page.goto('/?overlap=1');
    await loadViaFallback(page, file!);
    await expect(page.getByTestId('tray-card-0')).toBeVisible();
    const stage = stageButtons(page).filter({ hasText: 'Overlap' });
    await expect(stage).toBeEnabled();
    await stage.click();

    // Warm the engine boot out of the measurement: the first Calc pays it.
    const t0 = Date.now();
    await page.getByTestId('overlap-calc').click();
    for (const id of CHARTS) {
      await expect(page.getByTestId(`overlap-chart-${id}`)).toBeVisible({ timeout: 200_000 });
    }
    await expect(page.getByTestId('overlap-band').first()).toBeAttached();
    console.log(`OVERLAP_TIMING first Calc (includes engine boot): ${Date.now() - t0} ms`);

    // Second Calc on a warm engine: force a recompute by changing the kind.
    const t1 = Date.now();
    await page.getByTestId('overlap-kind').selectOption('transfer');
    await expect(page.getByTestId('overlap-chart-note-mass')).toBeVisible({ timeout: 200_000 });
    console.log(`OVERLAP_TIMING warm recompute (kind=transfer): ${Date.now() - t1} ms`);

    // Evidence open: lands with Task 9's evidence view.
    test.info().annotations.push({ type: 'skip-part', description: 'evidence-open timing waits for Task 9' });
  });
});
