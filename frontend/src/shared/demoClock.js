const initial = { offsetMs: 0, event: null };
let snapshot = initial;
const listeners = new Set();

export function isDemoClockEnabled(search = globalThis.location?.search) {
  return new URLSearchParams(search).get('demo') === 'true';
}

function update(offsetMs, kind) {
  if (!isDemoClockEnabled()) return;
  snapshot = {
    offsetMs,
    event: { kind, at: Date.now() + offsetMs, sequence: (snapshot.event?.sequence ?? 0) + 1 },
  };
  for (const listener of listeners) listener();
}

export const demoClock = {
  now: () => Date.now() + (isDemoClockEnabled() ? snapshot.offsetMs : 0),
  getSnapshot: () => isDemoClockEnabled() ? snapshot : initial,
  subscribe(listener) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  advanceHours(hours) {
    if ([1, 4, 24].includes(hours)) update(snapshot.offsetMs + hours * 3_600_000, 'advance');
  },
  advanceTo(at) {
    if (Number.isFinite(at) && at > demoClock.now()) update(at - Date.now(), 'advance');
  },
  triggerRepeat: () => update(snapshot.offsetMs, 'repeat'),
  triggerExpiry: () => update(snapshot.offsetMs, 'expiry'),
};
