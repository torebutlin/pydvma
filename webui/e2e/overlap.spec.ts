import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { expect, test, type Download, type Page } from '@playwright/test';
import { OVERLAP_CSV_COLUMNS } from '../src/lib/overlap/csv';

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

/** The file name stamp of an overlap save (`figureStamp` in lib/export/figureSave.ts). */
const STAMP = String.raw`\d{4}-\d\d-\d\d_\d{4}`;

/**
 * Click `testId` and return the download it fires (the fallback path:
 * Playwright's Chromium has no File System Access API, so every save is an
 * `<a download>`).
 */
async function saveVia(page: Page, testId: string): Promise<Download> {
  const downloadPromise = page.waitForEvent('download');
  await page.getByTestId(testId).click();
  return downloadPromise;
}

/** The bytes of a completed download's saved file. */
async function downloadBytes(download: Download): Promise<Buffer> {
  const path = await download.path();
  expect(path).toBeTruthy();
  return readFileSync(path!);
}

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

    // Save Figure before a Calc says what to do; no save buttons yet.
    await page.getByRole('button', { name: 'Save Figure' }).click();
    await expect(page.getByText('Calc the overlap first')).toBeVisible();
    await expect(page.getByTestId('overlap-save-csv')).toHaveCount(0);

    await page.getByTestId('overlap-calc').click();
    for (const id of CHARTS) {
      await expect(page.getByTestId(`overlap-chart-${id}`)).toBeVisible({ timeout: 200_000 });
    }

    // The band table CSV: the comment line, then the column header.
    const csv = await saveVia(page, 'overlap-save-csv');
    expect(csv.suggestedFilename()).toMatch(new RegExp(`^overlap-bands_${STAMP}\\.csv$`));
    const rows = (await downloadBytes(csv)).toString('utf8').split('\n');
    expect(rows[0].startsWith('# pydvma overlap')).toBe(true);
    expect(rows[1]).toBe(OVERLAP_CSV_COLUMNS.join(','));
    expect(rows.length).toBeGreaterThan(3);

    // One chart as a figure (PNG by default, 160 mm at 600 dpi: 3780 px wide).
    for (const id of CHARTS) await expect(page.getByTestId(`overlap-save-${id}`)).toBeVisible();
    const eta = await saveVia(page, 'overlap-save-eta');
    expect(eta.suggestedFilename()).toMatch(new RegExp(`^overlap-eta_${STAMP}\\.png$`));
    const etaPng = await downloadBytes(eta);
    expect(etaPng.readUInt32BE(16)).toBe(3780);
    expect(etaPng.length).toBeGreaterThan(10_000);

    // The top bar's Save Figure on this stage: the charts stacked, 4:5.
    page.once('dialog', (d) => { void d.accept('overlap-stack'); });
    const stackDl = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Save Figure' }).click();
    const stack = await stackDl;
    expect(stack.suggestedFilename()).toBe('overlap-stack.png');
    const stackPng = await downloadBytes(stack);
    expect(stackPng.readUInt32BE(16)).toBe(3780);
    expect(stackPng.readUInt32BE(20)).toBeGreaterThanOrEqual(Math.round(3780 * 5 / 4) - 2);

    const bands = page.getByTestId('overlap-band');
    await expect(bands.first()).toBeAttached();
    const regimes = await bands.evaluateAll((els) => els.map((e) => e.getAttribute('data-regime')));
    expect(regimes.some((r) => r === 'statistical' || r === 'undecided')).toBe(true);
    expect(regimes).toContain('separate');

    // Click a band that is neither empty nor noise.
    const target = page.locator(
      '[data-testid="overlap-band"][data-regime="separate"], [data-testid="overlap-band"][data-regime="statistical"], [data-testid="overlap-band"][data-regime="undecided"]');
    // force: the bands sit in a transparent pointer layer that Playwright's hit test reads as covered.
    await target.first().click({ force: true });
    const readout = page.getByTestId('overlap-readout');
    await expect(readout).toContainText('Hz');
    await expect(readout).toContainText(/statistical|undecided|separate peaks|under-resolved/);

    // The evidence view opens below the charts; the readout stays in view beside it.
    await page.setViewportSize({ width: 1024, height: 768 });
    await page.getByTestId('overlap-show-evidence').click();
    await expect(page.getByTestId('overlap-evidence')).toBeVisible({ timeout: 60_000 });
    for (const panel of ['correlation', 'curve', 'peaks']) {
      await expect(page.getByTestId(`overlap-evidence-${panel}`)).toBeVisible({ timeout: 60_000 });
    }
    await expect(page.getByTestId('overlap-evidence-peaks')).toContainText(/peaks/);
    await expect(readout).toBeInViewport();

    // Each evidence panel saves as its own figure, named by panel and band.
    const curve = await saveVia(page, 'overlap-save-evidence-curve');
    expect(curve.suggestedFilename()).toMatch(new RegExp(`^overlap-evidence-curve-band\\d+_${STAMP}\\.png$`));
    expect((await downloadBytes(curve)).length).toBeGreaterThan(10_000);

    // Step to the low end: an 'empty' band shows its reason in place of the panels.
    const prev = page.getByTestId('overlap-evidence-prev');
    const reason = page.getByTestId('overlap-evidence-reason');
    for (let i = 0; i < 30 && !(await reason.isVisible()); i++) {
      if (await prev.isDisabled()) break;
      await prev.click();
      await expect(page.getByTestId('overlap-evidence-busy')).toHaveCount(0, { timeout: 60_000 });
    }
    await expect(reason).toBeVisible();
    await expect(reason).not.toHaveText('');
    await expect(page.getByTestId('overlap-evidence-correlation')).toHaveCount(0);
    // A band without panels has nothing to save.
    await expect(page.getByTestId('overlap-save-evidence-curve')).toHaveCount(0);
    await expect(prev).toBeEnabled();
    await expect(page.getByTestId('overlap-evidence-next')).toBeEnabled();
    await page.getByTestId('overlap-evidence-close').click();
    await expect(page.getByTestId('overlap-evidence')).toHaveCount(0);

    // Kind -> transfer recomputes live; a transfer line has no mass.
    await page.getByTestId('overlap-kind').selectOption('transfer');
    await expect(page.getByTestId('overlap-chart-note-mass')).toContainText('not a point FRF', { timeout: 60_000 });
    // A chart showing only a note has no save button.
    await expect(page.getByTestId('overlap-save-mass')).toHaveCount(0);
    await expect(page.getByTestId('overlap-save-eta')).toBeVisible();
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

    // The first Calc pays the engine boot.
    const t0 = Date.now();
    await page.getByTestId('overlap-calc').click();
    for (const id of CHARTS) {
      await expect(page.getByTestId(`overlap-chart-${id}`)).toBeVisible({ timeout: 200_000 });
    }
    await expect(page.getByTestId('overlap-band').first()).toBeAttached();
    console.log(`OVERLAP_TIMING first Calc (includes engine boot): ${Date.now() - t0} ms`);

    // A repeat Calc on the warm engine, nothing changed: the engine answers an
    // identical request from its one-entry cache, so this is the cache-hit time.
    // The Calc button is replaced by Stop while it runs and is back when the new result has landed.
    const t2 = Date.now();
    await page.getByTestId('overlap-calc').click();
    await expect(page.getByTestId('overlap-calc')).toBeVisible({ timeout: 200_000 });
    await expect(page.getByTestId('overlap-band').first()).toBeAttached();
    console.log(`OVERLAP_TIMING repeat Calc, identical request (engine cache hit): ${Date.now() - t2} ms`);

    // A real recompute on the point path: another band set is a changed request
    // (live recompute after its 300 ms debounce, which this figure includes).
    // It has landed when the number of bands changes (octave has fewer than third-octave).
    const bandCount = await page.getByTestId('overlap-band').count();
    const t4 = Date.now();
    await page.getByTestId('overlap-bands').selectOption('octave');
    await expect(page.getByTestId('overlap-band')).not.toHaveCount(bandCount, { timeout: 200_000 });
    await expect(page.getByTestId('overlap-calc')).toBeVisible({ timeout: 200_000 });
    console.log(`OVERLAP_TIMING recompute, changed request (octave bands, point path, incl. 300 ms debounce): ${Date.now() - t4} ms`);

    // The default request again (third octaves, point path) on the warm engine. The
    // cache now holds the octave result, so this is a full recompute: the case the
    // spec's pyodide budgets are stated for.
    const t5 = Date.now();
    await page.getByTestId('overlap-bands').selectOption('third-octave');
    await expect(page.getByTestId('overlap-band')).toHaveCount(bandCount, { timeout: 200_000 });
    await expect(page.getByTestId('overlap-calc')).toBeVisible({ timeout: 200_000 });
    console.log(`OVERLAP_TIMING recompute, default request (third octaves, point path, incl. 300 ms debounce): ${Date.now() - t5} ms`);

    // Evidence open for one band (the engine's one-entry cache holds the result just computed).
    await page.getByTestId('overlap-band').and(page.locator('[data-regime="separate"], [data-regime="statistical"], [data-regime="undecided"]'))
      .first().click({ force: true });  // the bands sit in a transparent pointer layer
    const t3 = Date.now();
    await page.getByTestId('overlap-show-evidence').click();
    await expect(page.getByTestId('overlap-evidence-correlation')).toBeVisible({ timeout: 200_000 });
    console.log(`OVERLAP_TIMING evidence open (pyodide): ${Date.now() - t3} ms`);
    await page.getByTestId('overlap-evidence-close').click();

    // A recompute after a Kind change: the transfer path (no mass), not a second click on Calc.
    const t1 = Date.now();
    await page.getByTestId('overlap-kind').selectOption('transfer');
    await expect(page.getByTestId('overlap-chart-note-mass')).toBeVisible({ timeout: 200_000 });
    console.log(`OVERLAP_TIMING warm recompute (kind=transfer): ${Date.now() - t1} ms`);
  });
});
