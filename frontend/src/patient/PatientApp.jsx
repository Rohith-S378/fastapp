import React, { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ChevronRight, FlaskConical, Globe2 } from 'lucide-react';
import { useLocation } from 'react-router';
import pictograms from '../../../shared/catalog/identity_and_pictograms.json';
import { api, mockApprovedPlan, mockSigningPublicKey, useMocks } from '../shared/api.js';
import { demoClock, isDemoClockEnabled } from '../shared/demoClock.js';
import { verifyPlan } from '../shared/verifyPlan.js';
import { createAudioPlayer, languages } from './audio/player.js';
import EmptyScanScreen from './screens/EmptyScanScreen.jsx';
import LanguagePicker from './screens/LanguagePicker.jsx';
import './patient.css';

const languageKey = 'maatra-patient-language';
const maxPhotoSize = 8 * 1024 * 1024;
const supportedPhotos = ['image/jpeg', 'image/png', 'image/webp'];
const badges = Object.fromEntries(pictograms.identities.map((item) => [item.identity_id, item.badge_svg]));

function savedLanguage() {
  try {
    const language = localStorage.getItem(languageKey);
    return languages.includes(language) ? language : null;
  } catch { return null; }
}

function Speaker({ onClick, label = 'Replay audio' }) {
  return <button type="button" className="patient-button patient-speaker" aria-label={label} onClick={onClick}>
    <img src="/pictograms/speaker_play.svg" width="31" height="31" alt="" />
  </button>;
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
  const [example, setExample] = useState([]);
  const [sampleIndex, setSampleIndex] = useState(0);
  const [player] = useState(createAudioPlayer);
  const upload = useRef(null);
  const sample = demo ? example[sampleIndex] : null;
  const choosing = !language || selectingLanguage;

  useEffect(() => () => { upload.current?.abort(); player.dispose(); }, [player]);
  useEffect(() => {
    if (!sample || choosing) return;
    return demoClock.subscribe(() => {
      if (demoClock.getSnapshot().event?.kind === 'repeat') {
        void player.play(language, [], 'repeat').catch(() => setAudioFailed(true));
      }
    });
  }, [choosing, language, player, sample]);

  function say(lang, clips, cue) {
    setAudioFailed(false);
    void player.play(lang, clips, cue).catch(() => setAudioFailed(true));
  }

  function prompt() {
    if (sample) say(language, sample.clips, 'due');
    else if (result) say(language, [result.status === 'rejected_out_of_scope' ? 'state_rejected' : 'patient_upload_sent']);
    else say(language, [photo ? 'patient_consent' : 'state_empty_scan']);
  }

  function chooseLanguage(code) {
    try { localStorage.setItem(languageKey, code); } catch { /* Keep the active language in memory. */ }
    setLanguage(code);
    setSelectingLanguage(false);
    if (sample) say(code, sample.clips);
    else if (result) say(code, [result.status === 'rejected_out_of_scope' ? 'state_rejected' : 'patient_upload_sent']);
    else say(code, [photo ? 'patient_consent' : 'state_empty_scan']);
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
      setResult(response);
      setPhoto(null);
      say(language, [response.status === 'rejected_out_of_scope' ? 'state_rejected' : 'patient_upload_sent']);
    } catch {
      if (!controller.signal.aborted) setFailed(true);
    } finally {
      upload.current = null;
      if (!controller.signal.aborted) setSending(false);
    }
  }

  function returnToScan() {
    setExample([]);
    setResult(null);
    setPhoto(null);
    setFailed(false);
    say(language, ['state_empty_scan']);
  }

  async function openExample() {
    try {
      const plan = await verifyPlan(mockApprovedPlan, mockSigningPublicKey);
      setExample(plan.medicines.flatMap((medicine) => medicine.slots.map((slot) => ({
        badge: badges[medicine.identity_id], time: pictograms.time_slots[slot.time_slot], clips: slot.audio_clip_ids,
      }))));
      setSampleIndex(0);
      player.stop();
    } catch { setFailed(true); }
  }

  return (
    <main className="patient-shell">
      <h1 className="sr-only">Patient routine</h1>
      <div className="patient-surface">
        <div className="patient-toolbar">
          <img src="/icon-192.png" width="32" height="32" alt="" />
          <div className="patient-actions">
            {demo && !choosing && !photo && !result && !sample && <button className="patient-button patient-tool"
              type="button" aria-label="Open demo routine" onClick={openExample}><FlaskConical size={22} aria-hidden="true" /></button>}
            {language && !choosing && <button className="patient-button patient-tool" type="button" aria-label="Change language"
              disabled={sending} onClick={() => { player.stop(); setSelectingLanguage(true); }}><Globe2 size={23} aria-hidden="true" /></button>}
          </div>
        </div>
        {choosing ? <LanguagePicker current={language} onPreview={(code) => say(code, ['lang_sample'])} onChoose={chooseLanguage} /> :
          sample ? <section className="patient-stage" aria-label="Demo routine">
            <div className="patient-evidence">
              <img src={`/pictograms/${sample.time}`} width="76" height="76" alt="" />
              <img src={`/pictograms/${sample.badge}`} width="92" height="92" alt="" />
            </div>
            <Speaker onClick={prompt} />
            <div className="patient-actions">
              <button className="patient-button" type="button" aria-label="Return to scan" onClick={returnToScan}><ArrowLeft size={29} aria-hidden="true" /></button>
              <button className="patient-button patient-primary" type="button" aria-label="Next demo medicine"
                onClick={() => { player.stop(); setSampleIndex((index) => (index + 1) % example.length); }}><ChevronRight size={29} aria-hidden="true" /></button>
            </div>
          </section> : result ? <section className="patient-stage" aria-label={result.status === 'rejected_out_of_scope' ? 'Prescription needs review' : 'Prescription sent for review'}>
            <img className="patient-result" src={`/pictograms/${result.status === 'rejected_out_of_scope' ? 'stop_hand' : 'pharmacist_help'}.svg`}
              width="112" height="112" alt="" />
            <Speaker onClick={prompt} />
            <button className="patient-button" type="button" aria-label="Return to scan" onClick={returnToScan}><ArrowLeft size={29} aria-hidden="true" /></button>
          </section> : <EmptyScanScreen language={language} hasPhoto={Boolean(photo)} sending={sending} failed={failed}
            onSelect={selectPhoto} onCancel={returnToScan} onSend={sendPhoto} onSpeak={prompt} />}
        {audioFailed && <p className="sr-only" role="status">Audio could not play. Tap the speaker to try again.</p>}
      </div>
    </main>
  );
}
