/**
 * Tests for the stages store — verifies the stage list, capability
 * gates, the Live tab's position in the ribbon, and the beta marks.
 */
import { get } from 'svelte/store';
import { expect, test, beforeEach } from 'vitest';
import {
  STAGES, activeStage, betaRequested, capabilities, disabledStageTitle, enabledStages, stageFlags, visibleStages, type StageDef,
} from '../../src/lib/stores/stages';

beforeEach(() => {
  capabilities.set({ liveSource: false, fitEngine: false });
});

test('the app opens on Setup, the first stage of the workflow', () => {
  expect(get(activeStage)).toBe('setup');
  expect(STAGES[0].id).toBe('setup');
});

test('the ribbon follows a measurement: set up, watch, record, analyse, export', () => {
  expect(visibleStages(STAGES, false).map((s) => s.label)).toEqual([
    'Setup', 'Live', 'Acquire', 'Time', 'Frequency', 'TF', 'Fit', 'Sonogram', 'Nonlin', 'Export',
  ]);
});

test('Live stage is gated on liveSource', () => {
  const liveDef = STAGES.find((s) => s.id === 'live');
  expect(liveDef).toBeDefined();
  expect(liveDef!.needs).toBe('liveSource');
});

test('Live is disabled when liveSource is false', () => {
  const stages = get(enabledStages);
  const live = stages.find((s) => s.id === 'live');
  expect(live).toBeDefined();
  expect(live!.enabled).toBe(false);
});

test('Live is enabled when liveSource flips true', () => {
  capabilities.set({ liveSource: true, fitEngine: false });
  const stages = get(enabledStages);
  const live = stages.find((s) => s.id === 'live');
  expect(live!.enabled).toBe(true);
});

test('all ten stages are present, plus the flagged Overlap right after Fit', () => {
  expect(STAGES).toHaveLength(11);
  const ids = STAGES.map((s) => s.id);
  expect(ids).toEqual([
    'setup', 'live', 'acquire', 'time', 'frequency', 'tf', 'fit', 'overlap', 'sono', 'bla', 'export',
  ]);
});

test('Nonlin (BLA) sits after Sonogram, shows the TF view and gates on a live source', () => {
  const bla = STAGES.find((s) => s.id === 'bla');
  expect(bla).toBeDefined();
  expect(bla!.label).toBe('Nonlin');
  expect(bla!.view).toBe('tf');
  // It DRIVES the output and captures, so it needs a live source like Acquire.
  expect(bla!.needs).toBe('liveSource');
  const ids = STAGES.map((s) => s.id);
  expect(ids.indexOf('bla')).toBe(ids.indexOf('sono') + 1);
});

test('Nonlin follows the liveSource capability gate', () => {
  expect(get(enabledStages).find((s) => s.id === 'bla')!.enabled).toBe(false);
  capabilities.set({ liveSource: true, fitEngine: false });
  expect(get(enabledStages).find((s) => s.id === 'bla')!.enabled).toBe(true);
});

test('Nonlin is marked beta and every listed stage is either finished or beta', () => {
  expect(STAGES.find((s) => s.id === 'bla')!.status).toBe('beta');
  // No stage is hidden today and Overlap needs its flag, so a normal page lists all ten.
  expect(get(enabledStages).map((s) => s.id)).toEqual(STAGES.map((s) => s.id).filter((i) => i !== 'overlap'));
});

test('?beta=1, and only that, asks for hidden stages', () => {
  expect(betaRequested('?beta=1')).toBe(true);
  expect(betaRequested('?narrow=1&beta=1')).toBe(true);
  expect(betaRequested('')).toBe(false);
  expect(betaRequested('?beta=0')).toBe(false);
  expect(betaRequested('?beta')).toBe(false);
});

test('hidden stages are listed only when asked for; beta ones always', () => {
  const stages: StageDef[] = [
    { id: 'time', label: 'Time', view: 'time', needs: 'none' },
    { id: 'bla', label: 'Nonlin', view: 'tf', needs: 'liveSource', status: 'beta' },
    { id: 'sono', label: 'Draft', view: 'sono', needs: 'none', status: 'hidden' },
  ];
  expect(visibleStages(stages, false).map((s) => s.label)).toEqual(['Time', 'Nonlin']);
  expect(visibleStages(stages, true).map((s) => s.label)).toEqual(['Time', 'Nonlin', 'Draft']);
});

test('?overlap=1, and only that, sets the overlap flag', () => {
  expect(stageFlags('?overlap=1').has('overlap')).toBe(true);
  expect(stageFlags('?fixture=3ch&overlap=1').has('overlap')).toBe(true);
  expect(stageFlags('?overlap=0').has('overlap')).toBe(false);
  expect(stageFlags('').has('overlap')).toBe(false);
});

test('a flagged stage is listed only when its flag is set, right after Fit', () => {
  expect(visibleStages(STAGES, false).map((s) => s.id)).not.toContain('overlap');
  expect(visibleStages(STAGES, true).map((s) => s.id)).not.toContain('overlap');
  const ids = visibleStages(STAGES, false, new Set(['overlap'])).map((s) => s.id);
  expect(ids.indexOf('overlap')).toBe(ids.indexOf('fit') + 1);
  const ov = STAGES.find((s) => s.id === 'overlap')!;
  expect(ov).toMatchObject({ label: 'Overlap', view: null, needs: 'fitEngine', flag: 'overlap' });
});

test('a disabled stage tab names itself', () => {
  const t = (id: string) => disabledStageTitle(STAGES.find((s) => s.id === id)!);
  expect(t('fit')).toBe('Fit needs a computed transfer function — run Calc TF first');
  expect(t('overlap')).toBe('Overlap needs a computed transfer function — run Calc TF first');
  expect(t('acquire')).toBe('Recording from a live input arrives in a future update');
});
