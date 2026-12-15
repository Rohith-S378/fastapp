import React, { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { ArrowLeft, CalendarDays, Check, CircleHelp, Undo2, Volume2, X } from 'lucide-react';
import pictograms from '../../../../shared/catalog/identity_and_pictograms.json';
import { demoClock } from '../../shared/demoClock.js';
import { canUndo, dayProgress, dayStart, readSchedule, UNDO_MS } from '../engine/scheduler.js';
import { routineNow } from '../engine/useRoutine.js';

const badges = Object.fromEntries(pictograms.identities.map((item) => [item.identity_id, item.badge_svg]));

function Icon({ name, size = 56 }) {
  return <img src={`/pictograms/${name}`} width={size} height={size} alt="" />;
}

function Action({ label, primary = false, onClick, children }) {
  return <button type="button" className={`patient-button${primary ? ' patient-primary' : ''}`} aria-label={label} onClick={onClick}>{children}</button>;
}

function Arc({ now, next }) {
  const point = (at) => {
    const angle = dayProgress(at) * Math.PI;
    return { cx: 120 - 101 * Math.cos(angle), cy: 113 - 85 * Math.sin(angle) };
  };
  return (
    <div className="patient-day-arc" role="img" aria-label={next ? 'Current time and next dose' : 'Current time. No upcoming dose.'}>
      <svg viewBox="0 0 240 127" aria-hidden="true">
        <path d="M19 113 A101 85 0 0 1 221 113" fill="none" stroke="#d4c8ea" strokeWidth="7" strokeLinecap="round" />
        {next && <circle {...point(next.at)} r="7" fill="#a15317" stroke="#fff" strokeWidth="2" />}
        <circle {...point(now)} r="6" fill="#5039a5" stroke="#fff" strokeWidth="2" />
      </svg>
      <div><Icon name="time_sunrise.svg" size={38} /><Icon name="time_moon.svg" size={38} /></div>
    </div>
  );
}

function History({ doses, now, onBack }) {
  const grouped = Object.groupBy(doses.filter((dose) => dose.at <= now), (dose) => dayStart(dose.at));
  return <aside className="patient-stage patient-history" aria-label="Read-only dose history">
    <CalendarDays size={42} aria-hidden="true" />
    <div className="patient-day-cards">
      {Object.entries(grouped).reverse().map(([day, entries]) => <div className="patient-day-card" key={day} role="group"
        aria-label={new Date(Number(day)).toLocaleDateString('en-IN', { dateStyle: 'full', timeZone: 'Asia/Kolkata' })}>
        {entries.map((dose) => <div key={dose.id} className="patient-history-dose" aria-label={`${dose.slot}: ${dose.state}`} role="img">
          <Icon name={pictograms.time_slots[dose.slot]} size={29} />
          {dose.state === 'taken' && <Icon name="done_tick.svg" size={24} />}
          {['expired', 'missed'].includes(dose.state) && <Icon name="missed_cross.svg" size={24} />}
        </div>)}
      </div>)}
    </div>
    <Action label="Back to routine" onClick={onBack}><ArrowLeft size={28} aria-hidden="true" /></Action>
  </aside>;
}

export default function RoutineScreen({ routine, language, speak, stopAudio, record, undo, demo }) {
  const [wall, setWall] = useState(Date.now);
  const [history, setHistory] = useState(false);
  const [dismissed, setDismissed] = useState(null);
  const [forcedRepeat, setForcedRepeat] = useState(null);
  const [forcedExpiry, setForcedExpiry] = useState(null);
  const events = useSyncExternalStore(demoClock.subscribe, demoClock.getSnapshot);
  const handled = useRef(events.event?.sequence);
  const now = routineNow();
  const wallNow = Math.max(wall, Date.now());
  const schedule = readSchedule(routine.rules, now, routine.log);
  const selectedExpiry = demo && forcedExpiry ? schedule.doses.find((entry) => entry.id === forcedExpiry && entry.state === 'expired') : null;
  const due = selectedExpiry ? null : schedule.due[0];
  const undoable = schedule.doses.reduce((latest, dose) => canUndo(dose.recorded, wallNow) &&
    (!latest || dose.recorded.wallAt > latest.recorded.wallAt) ? dose : latest, null);
  const dose = selectedExpiry ?? due ?? schedule.expired;
  const repeat = due && dismissed !== due.id && (forcedRepeat === due.id || now >= due.repeatAt);
  const mode = history ? 'history' : undoable ? 'undo' : repeat ? 'repeat' : due ? 'due' : dose ? 'expired' : 'idle';
  const group = mode === 'due' ? schedule.doses.filter((item) => item.at <= now && now < item.expiresAt) : [];

  useEffect(() => {
    const ticker = setInterval(() => setWall(Date.now()), 250);
    return () => clearInterval(ticker);
  }, []);

  useEffect(() => {
    const event = events.event;
    if (!demo || !event || handled.current === event.sequence) return;
    handled.current = event.sequence;
    if (!due) return;
    if (event.kind === 'repeat') { setDismissed(null); setForcedRepeat(due.id); }
    if (event.kind === 'expiry') {
      setForcedExpiry(due.id);
      demoClock.advanceTo(due.expiresAt);
    }
  }, [demo, due, events]);

  const clips = mode === 'due' ? dose.clips : mode === 'repeat' ? ['state_repeat_q'] :
    mode === 'expired' ? [dose.highRisk ? 'state_expired_high_risk' : 'state_expired_q'] : ['state_idle_ok'];
  const cue = mode === 'due' || mode === 'repeat' ? mode : undefined;
  const alertKey = ['due', 'repeat', 'expired'].includes(mode) ? `${mode}:${dose.id}` : null;
  const previousAlert = useRef(null);
  useEffect(() => {
    if (previousAlert.current === alertKey) return;
    previousAlert.current = alertKey;
    if (!alertKey) { stopAudio(); return; }
    if (cue) navigator.vibrate?.(cue === 'due' ? [160] : [85, 70, 85]);
    speak(language, clips, cue);
  }, [alertKey, clips, cue, language, speak, stopAudio]);

  if (history) return <History doses={schedule.doses} now={now} onBack={() => setHistory(false)} />;
  if (undoable) {
    const remaining = Math.max(0, 1 - (wallNow - undoable.recorded.wallAt) / UNDO_MS);
    return <section className="patient-stage" aria-label="Dose recorded">
      <Icon name="done_tick.svg" size={100} />
      <button className="patient-button patient-undo" style={{ '--undo-fill': `${remaining * 100}%` }}
        type="button" aria-label="Undo dose confirmation" onClick={() => undo(undoable)}><Undo2 size={28} aria-hidden="true" /></button>
    </section>;
  }
  if (!dose) return <section className="patient-stage" aria-label="Waiting for next dose">
    <Arc now={now} next={schedule.next} />
    <div className="patient-actions">
      <Action label="Replay audio" onClick={() => speak(language, clips)}><Volume2 size={24} aria-hidden="true" /></Action>
      <Action label="Open dose history" onClick={() => setHistory(true)}><CalendarDays size={25} aria-hidden="true" /></Action>
    </div>
  </section>;

  return <section className={`patient-stage patient-dose patient-dose-${mode}`}
    aria-label={mode === 'due' ? 'Dose due' : mode === 'repeat' ? 'Already taken?' : 'Expired dose review'}>
    {group.length > 1 &&
      <div className="patient-progress" role="img" aria-label="Progress through doses">
        {group.map((item) => (
          <span key={item.id} className={item.id === dose.id || item.state === 'taken' ? 'filled' : ''} />
        ))}
      </div>}
    <div className="patient-evidence">
      <Icon name={badges[dose.identity]} size={92} />
      {mode !== 'due' && <CircleHelp size={48} aria-hidden="true" />}
    </div>
    {mode === 'due' && <div className="patient-evidence" aria-label="Dose and food pictograms">
      <div className="patient-pills">{Array.from({ length: dose.quantity }, (_value, index) => <Icon key={index} name={pictograms.forms[dose.form]} size={44} />)}</div>
      <Icon name={pictograms.food_rules[dose.food]} size={58} />
    </div>}
    <Action label="Replay audio" onClick={() => speak(language, clips, cue)}><Volume2 size={24} aria-hidden="true" /></Action>
    <div className="patient-actions">
      {mode !== 'due' && <Action label="I did not take it" onClick={() => {
        if (mode === 'expired') void record(dose, 'missed', true);
        else { setDismissed(dose.id); setForcedRepeat(null); }
      }}><X size={30} aria-hidden="true" /></Action>}
      <button type="button" className="patient-button patient-confirm" aria-label={mode === 'due' ? 'Confirm dose taken' : 'I already took it'}
        onClick={() => record(dose, 'taken', mode === 'expired')}><Check size={36} aria-hidden="true" /></button>
    </div>
    {mode !== 'repeat' && <Action label="Open dose history" onClick={() => setHistory(true)}><CalendarDays size={25} aria-hidden="true" /></Action>}
  </section>;
}
