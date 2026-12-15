import assert from 'node:assert/strict';
import { test } from 'node:test';
import { demoClock, isDemoClockEnabled } from './demoClock.js';

test('demo events only change the clock when the URL opts in', (context) => {
  const fixedTime = 1_800_000_000_000;
  context.mock.method(Date, 'now', () => fixedTime);
  const originalLocation = globalThis.location;
  context.after(() => { globalThis.location = originalLocation; });
  globalThis.location = { search: '?demo=false' };
  const kinds = [];
  const unsubscribe = demoClock.subscribe(() => kinds.push(demoClock.getSnapshot().event.kind));
  context.after(unsubscribe);

  assert.equal(isDemoClockEnabled(), false);
  demoClock.advanceHours(24);
  demoClock.triggerRepeat();
  assert.equal(demoClock.now(), fixedTime);
  assert.deepEqual(kinds, []);

  globalThis.location = { search: '?demo=true' };
  demoClock.advanceHours(1);
  demoClock.advanceHours(4);
  demoClock.advanceHours(24);
  demoClock.triggerRepeat();
  demoClock.triggerRepeat();
  demoClock.triggerExpiry();
  assert.equal(demoClock.now(), fixedTime + 29 * 3_600_000);
  assert.equal(demoClock.getSnapshot().event.sequence, 6);
  assert.deepEqual(kinds, ['advance', 'advance', 'advance', 'repeat', 'repeat', 'expiry']);

  globalThis.location = { search: '' };
  assert.equal(demoClock.now(), fixedTime);
  assert.equal(demoClock.getSnapshot().event, null);
});
