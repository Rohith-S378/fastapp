import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowLeft, FlaskConical, Globe2, Volume2 } from 'lucide-react';
import { useLocation } from 'react-router';
import BrandMark from '../shared/BrandMark.jsx';
import { api, mockApprovedPlan, useMocks } from '../shared/api.js';
import { isDemoClockEnabled } from '../shared/demoClock.js';
import { createAudioPlayer, languages } from './audio/player.js';
import { routineNow, useRoutine } from './engine/useRoutine.js';
import EmptyScanScreen from './screens/EmptyScanScreen.jsx';
import LanguagePicker from './screens/LanguagePicker.jsx';
import PendingQRScreen from './screens/PendingQRScreen.jsx';
import RoutineScreen from './screens/RoutineScreen.jsx';
import './patient.css';

const languageKey = 'maatra-patient-language';
const handoffKey = 'maatra-patient-handoff';
const maxPhotoSize = 8 * 1024 * 1024;
const supportedPhotos = ['image/jpeg', 'image/png', 'image/webp'];
const barriers = {
  stopped: { label: 'Routine stopped', clip: 'state_stop' },
  rejected: { label: 'Prescription needs review', clip: 'state_rejected' },
  tampered: { label: 'Plan could not be verified', clip: 'state_rejected' },
};

function savedLanguage() {
  try {
    const language = localStorage.getItem(languageKey);
    return languages.includes(language) ? language : null;
  } catch { return null; }
}

export default function PatientApp() {
  const { search } = useLocation();
  const demo = useMocks && isDemoClockEnabled(search);
  const [language, setLanguage] = useState(savedLanguage);
  const [selectingLanguage, setSelectingLanguage] = useState(false);
  const [photo, setPhoto] = useState(null);
  const [result, setResult] = useState(null);
  const [sending, setSending] = useState(false);
  const [failed, setFailed] = useState(false);
  const [audioFailed, setAudioFailed] = useState(false);
  const [dismissed, setDismissed] = useState(false);
  const [player] = useState(createAudioPlayer);
  const upload = useRef(null);
  const returned = useRef(false);
  const { routine, status, activate, record, undo } = useRoutine();
  const choosing = !language || selectingLanguage;
  const planStatus = routine?.plan.status;
  const revoked = planStatus === 'stopped' || planStatus === 'rejected';
  const condition = ['rejected', 'rejected_out_of_scope'].includes(result?.status) ? 'rejected' : result ? null :
    status === 'tampered' ? 'tampered' : revoked ? planStatus : null;
  const barrier = condition && !dismissed ? barriers[condition] : null;
  const activeRoutine = routine && !revoked && !result;
  const intake = choosing || (!barrier && !activeRoutine && status !== 'loading');

  useEffect(() => () => { upload.current?.abort(); player.dispose(); }, [player]);
  useEffect(() => {
    const rxId = new URLSearchParams(search).get('rx');
    if (status === 'ready' && language && !routine && !returned.current && !result && !photo &&
        rxId && /^[A-Za-z0-9_-]{1,128}$/.test(rxId)) {
      returned.current = true;
      if (useMocks) {
        setResult({ rx_id: rxId });
      } else {
        try {
          const handoff = JSON.parse(localStorage.getItem(handoffKey));
          if (handoff?.rx_id === rxId && typeof handoff.patient_token === 'string' && handoff.patient_token) {
            setResult({ rx_id: rxId, patient_token: handoff.patient_token });
          }
        } catch { /* The intact upload tab can still poll. */ }
      }
    }
  }, [language, photo, result, routine, search, status]);

  const say = useCallback((lang, clips, cue) => {
    setAudioFailed(false);
    void player.play(lang, clips, cue).catch(() => setAudioFailed(true));
  }, [player]);

  useEffect(() => {
    if (barrier && language && !choosing) {
      navigator.vibrate?.([240, 120, 240]);
      say(language, [barrier.clip]);
    }
  }, [barrier, choosing, language, say]);

  function scanPrompt(code = language) {
    say(code, [photo ? 'patient_consent' : 'state_empty_scan']);
  }

  function chooseLanguage(code) {
    try { localStorage.setItem(languageKey, code); } catch { /* Use the in-memory preference. */ }
    setLanguage(code);
    setSelectingLanguage(false);
    if (barrier) say(code, [barrier.clip]);
    else if (result) say(code, [result.claim_token ? 'state_pending_qr' : 'patient_upload_sent']);
    else if (!activeRoutine) scanPrompt(code);
  }

  function selectPhoto(file) {
    setFailed(false);
    if (!file.size || file.size > maxPhotoSize || !supportedPhotos.includes(file.type)) {
      setFailed(true);
      return;
    }
    setPhoto(file);
    say(language, ['patient_consent']);
  }

  async function sendPhoto() {
    if (!photo || upload.current) return;
    const controller = new AbortController();
    upload.current = controller;
    setSending(true);
    setFailed(false);
    player.stop();
    try {
      const response = await api.uploadPrescription(photo, true, { signal: controller.signal });
      if (controller.signal.aborted) return;
      if (!useMocks && response.patient_token) {
        try {
          localStorage.setItem(handoffKey, JSON.stringify({ rx_id: response.rx_id, patient_token: response.patient_token }));
        } catch { /* The upload tab can poll using the in-memory token. */ }
      }
      setResult(response);
      setPhoto(null);
      setDismissed(false);
      if (!['rejected', 'rejected_out_of_scope'].includes(response.status)) {
        say(language, response.claim_token ? ['patient_upload_sent', 'state_pending_qr'] : ['patient_upload_sent']);
      }
    } catch {
      if (!controller.signal.aborted) setFailed(true);
    } finally {
      upload.current = null;
      if (!controller.signal.aborted) setSending(false);
    }
  }

  function returnToScan() {
    setDismissed(true);
    setResult(null);
    setPhoto(null);
    setFailed(false);
    say(language, ['state_empty_scan']);
  }

  async function receiveStatus(next) {
    setDismissed(false);
    if (next.status === 'rejected') {
      setResult({ status: 'rejected' });
      return;
    }
    player.stop();
    const envelope = next.status === 'signed' ? next.signed_plan : next;
    await activate(envelope, { demoStart: useMocks ? routineNow() + 3_600_000 : undefined, expectedStatus: next.status });
    setResult(null);
  }

  function openExample() {
    player.stop();
    setDismissed(false);
    void activate(mockApprovedPlan, { demoStart: routineNow() + 3_600_000 });
  }

  return (
    <main className={`patient-shell${intake ? ' patient-intake' : ''}`}>
      <h1 className="sr-only">Patient routine</h1>
      <div className="patient-surface">
        <div className="patient-toolbar">
          <BrandMark />
          <div className="patient-actions">
            {demo && !choosing && !photo && !result && !activeRoutine && !barrier && status !== 'loading' &&
              <button className="patient-button patient-tool" type="button" aria-label="Open demo routine" onClick={openExample}>
                <FlaskConical size={22} aria-hidden="true" />
              </button>}
            {language && !choosing && <button className="patient-button patient-tool" type="button" aria-label="Change language"
              disabled={sending} onClick={() => { player.stop(); setSelectingLanguage(true); }}><Globe2 size={23} aria-hidden="true" /></button>}
          </div>
        </div>
        {choosing ? <LanguagePicker current={language} onPreview={(code) => say(code, ['lang_sample'])} onChoose={chooseLanguage} /> :
          barrier ? <section className="patient-stage patient-stop" aria-label={barrier.label}>
            <div className="patient-evidence">
              <img src="/pictograms/stop_hand.svg" width="102" height="102" alt="" />
              <img src="/pictograms/pharmacist_help.svg" width="70" height="70" alt="" />
            </div>
            <div className="patient-actions">
              <button className="patient-button" type="button" aria-label="Return to scan" onClick={returnToScan}><ArrowLeft size={28} aria-hidden="true" /></button>
              <button className="patient-button patient-speaker" type="button" aria-label="Replay audio" onClick={() => say(language, [barrier.clip])}>
                <Volume2 size={28} aria-hidden="true" />
              </button>
            </div>
          </section> : result && !condition ? <PendingQRScreen result={result} onStatus={receiveStatus}
            onBack={returnToScan} onSpeak={() => say(language, [result.claim_token ? 'state_pending_qr' : 'patient_upload_sent'])} /> :
          activeRoutine ? <RoutineScreen key={routine.envelope.signature} routine={routine} language={language}
            speak={say} stopAudio={player.stop} record={record} undo={undo} demo={demo} /> :
          status === 'loading' ? <section className="patient-stage" aria-label="Checking saved routine" aria-busy="true" /> :
          <EmptyScanScreen language={language} photo={photo} sending={sending} failed={failed}
            onSelect={selectPhoto} onRetake={returnToScan} onSend={sendPhoto} onSpeak={() => scanPrompt()} />}
        {audioFailed && <p className="sr-only" role="status">Audio could not play. Tap the speaker to try again.</p>}
        {intake && <div className="patient-botanical" aria-hidden="true" />}
      </div>
    </main>
  );
}
