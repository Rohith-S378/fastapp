import React, { useEffect, useState, useSyncExternalStore } from 'react';
import { useLocation } from 'react-router';
import { demoClock, isDemoClockEnabled } from './demoClock.js';

function DemoClockPanel() {
  const { event } = useSyncExternalStore(demoClock.subscribe, demoClock.getSnapshot);
  const [time, setTime] = useState(demoClock.now);

  useEffect(() => {
    const timer = setInterval(() => setTime(demoClock.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const displayed = new Date(Math.max(time, event?.at ?? time));
  return (
    <aside className="demo-clock fixed right-4 bottom-4 z-50 flex flex-col gap-2 rounded-xl p-3" aria-label="Demo clock">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <strong>Demo clock</strong>
        <time dateTime={displayed.toISOString()}>{displayed.toLocaleString()}</time>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => demoClock.advanceHours(1)}>+1 hour</button>
        <button type="button" onClick={() => demoClock.advanceHours(4)}>+4 hours</button>
        <button type="button" onClick={() => demoClock.advanceHours(24)}>+1 day</button>
        <button type="button" onClick={demoClock.triggerRepeat}>Trigger repeat</button>
        <button type="button" onClick={demoClock.triggerExpiry}>Trigger expiry</button>
      </div>
      <span role="status">{event && `${{ advance: 'Time advanced', repeat: 'Repeat triggered', expiry: 'Expiry triggered' }[event.kind]} · Event ${event.sequence}`}</span>
    </aside>
  );
}

export default function DemoClockControls() {
  const { search } = useLocation();
  return isDemoClockEnabled(search) ? <DemoClockPanel /> : null;
}
