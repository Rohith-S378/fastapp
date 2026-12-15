import { useCallback, useEffect, useRef, useState } from 'react';
import { mockSigningPublicKey, useMocks } from '../../shared/api.js';
import { demoClock } from '../../shared/demoClock.js';
import { verifyPlan } from '../../shared/verifyPlan.js';
import { canUndo, compilePlan } from './scheduler.js';
import { changeAdherence, readRoutine, saveRoutine } from './storage.js';

const scope = useMocks ? 'mock' : 'live';
const publicKey = useMocks ? mockSigningPublicKey : undefined;
export const routineNow = () => useMocks ? demoClock.now() : Date.now();

function hydrate(record, plan) {
  return { ...record, plan, rules: compilePlan(plan, useMocks ? record.demoStart : undefined) };
}

export function useRoutine() {
  const [routine, setRoutine] = useState(null);
  const [status, setStatus] = useState('loading');
  const channel = useRef(null);
  const generation = useRef(0);
  const activating = useRef(false);

  const restore = useCallback(async () => {
    if (activating.current) return;
    const ticket = generation.current;
    try {
      const record = await readRoutine(scope);
      const next = record ? hydrate(record, await verifyPlan(record.envelope, publicKey)) : null;
      if (ticket === generation.current) {
        setRoutine(next);
        setStatus('ready');
      }
    } catch {
      if (ticket === generation.current) {
        setRoutine(null);
        setStatus('tampered');
      }
    }
  }, []);

  useEffect(() => {
    void restore();
    if (typeof BroadcastChannel === 'function') {
      channel.current = new BroadcastChannel(`maatra-routine-${scope}`);
      channel.current.onmessage = restore;
    }
    function onVisible() { if (!document.hidden) void restore(); }
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      generation.current++;
      channel.current?.close();
      channel.current = null;
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [restore]);

  async function activate(envelope, { demoStart, expectedStatus } = {}) {
    const ticket = ++generation.current;
    activating.current = true;
    try {
      const plan = await verifyPlan(envelope, publicKey);
      if (expectedStatus === 'stopped' && plan.status !== 'stopped') throw new Error('Unverified stop status');
      const start = useMocks ? demoStart : undefined;
      const rules = compilePlan(plan, start);
      if (generation.current !== ticket) return;
      const record = await saveRoutine(scope, envelope, plan.plan_id, start);
      if (generation.current !== ticket) return;
      setRoutine({ ...record, plan, rules });
      setStatus('ready');
      channel.current?.postMessage('changed');
    } catch {
      if (generation.current !== ticket) return;
      setRoutine(null);
      setStatus('tampered');
    } finally {
      if (generation.current === ticket) activating.current = false;
    }
  }

  async function update(updateLog) {
    if (!routine) return;
    try {
      const { log } = await changeAdherence(scope, routine.envelope, updateLog);
      setRoutine((current) => current?.envelope.signature === routine.envelope.signature ? { ...current, log } : current);
      channel.current?.postMessage('changed');
    } catch { await restore(); }
  }

  function record(dose, action, retrospective = false) {
    return update((log) => {
      const now = routineNow();
      const valid = retrospective ? now >= dose.expiresAt : now >= dose.at && now < dose.expiresAt;
      if (valid && !log[dose.id]) log[dose.id] = { action, at: now, wallAt: Date.now() };
      return log;
    });
  }

  function undo(dose) {
    return update((log) => {
      if (log[dose.id]?.wallAt === dose.recorded.wallAt && canUndo(log[dose.id], Date.now())) delete log[dose.id];
      return log;
    });
  }

  return { routine, status, activate, record, undo };
}
