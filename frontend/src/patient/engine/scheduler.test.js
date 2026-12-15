import assert from 'node:assert/strict';
import { test } from 'node:test';
import { canUndo, compilePlan, DAY, readSchedule, UNDO_MS } from './scheduler.js';

const hour = 3_600_000;
const issue = '2026-12-15T02:15:00Z';
const slot = (time_slot, scheduled_time) => ({ time_slot, scheduled_time, quantity: 1, food_rule: 'anytime', grace_minutes: 120 });
const plan = {
  plan_id: 'signed-demo', issued_at: issue,
  medicines: [{ med_id: 'm1', identity_id: 'blue_circle', form: 'tablet', duration_days: 2, high_risk: true,
    slots: [slot('morning', '08:00'), slot('afternoon', '09:00')] }],
};

test('IST slots use absolute times and overlapping grace stops at the next dose', () => {
  const rules = compilePlan(plan);
  const dueAt = Date.parse('2026-12-15T02:30:00Z');
  assert.equal(readSchedule(rules, dueAt - 1).next.at, dueAt);
  const first = readSchedule(rules, dueAt).due[0];
  assert.equal(first.expiresAt, dueAt + hour);
  const next = readSchedule(rules, dueAt + hour);
  assert.equal(next.due.length, 1);
  assert.equal(next.due[0].slot, 'afternoon');
  assert.equal(next.expired.id, first.id);
  assert.equal(next.expired.highRisk, true);
  assert.equal(readSchedule(rules, dueAt + 2 * DAY).next, undefined);
});

test('taken entries are excluded from due and expired cards, with ten seconds to undo', () => {
  const rules = compilePlan(plan);
  const at = Date.parse('2026-12-15T02:30:00Z');
  const dose = readSchedule(rules, at).due[0];
  const entry = { action: 'taken', wallAt: 50 };
  const log = { [dose.id]: entry };
  assert.equal(readSchedule(rules, at, log).due.length, 0);
  assert.equal(readSchedule(rules, dose.expiresAt, log).expired, undefined);
  assert.equal(canUndo(entry, 50 + UNDO_MS - 1), true);
  assert.equal(canUndo(entry, 50 + UNDO_MS), false);
});

test('doses before approval are excluded and malformed or stopped plans cannot prompt', () => {
  const late = { ...plan, issued_at: '2026-12-15T03:00:00Z' };
  assert.equal(readSchedule(compilePlan(late), Date.parse(late.issued_at)).next.slot, 'afternoon');
  assert.deepEqual(compilePlan({ ...plan, status: 'stopped' }), []);
  assert.throws(() => compilePlan({ ...plan, medicines: [{ ...plan.medicines[0], form: 'syrup' }] }), /Unsupported medicine/);
});
