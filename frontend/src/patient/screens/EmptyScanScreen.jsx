import React, { useRef } from 'react';
import { ArrowUpFromLine, Check, Image, RotateCcw, X } from 'lucide-react';
import prompts from '../../../../shared/catalog/audio_manifest.json';

const consent = prompts.clips.find((clip) => clip.clip_id === 'patient_consent');
const accept = 'image/jpeg,image/png,image/webp';

export default function EmptyScanScreen({ language, hasPhoto, sending, failed, onSelect, onCancel, onSend, onSpeak }) {
  const fileInput = useRef(null);
  return (
    <section className="patient-stage" aria-label={hasPhoto ? 'Confirm prescription upload' : 'Scan prescription'}>
      <input ref={fileInput} aria-label="Prescription photo" type="file" accept={accept} capture="environment" hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = '';
          if (file) onSelect(file);
        }} />
      {hasPhoto ? (
        <>
          <div className="patient-captured" role="img" aria-label="Prescription photo captured">
            <Image size={64} strokeWidth={1.6} aria-hidden="true" />
            <span><Check size={24} aria-hidden="true" /></span>
          </div>
          <p className="sr-only" id="photo-consent" lang={language}>{consent[language]}</p>
          <button className="patient-button patient-speaker" type="button" aria-label="Play upload consent" onClick={onSpeak}>
            <img src="/pictograms/speaker_play.svg" alt="" width="31" height="31" />
          </button>
          <div className="patient-actions" aria-busy={sending}>
            <button className="patient-button" type="button" aria-label="Cancel photo" disabled={sending} onClick={onCancel}>
              <X size={29} aria-hidden="true" />
            </button>
            <button className="patient-button patient-primary" type="button" aria-label="Agree and send photo"
              aria-describedby="photo-consent" disabled={sending} onClick={onSend}>
              <ArrowUpFromLine size={29} aria-hidden="true" />
            </button>
          </div>
        </>
      ) : (
        <>
          <button className="patient-button patient-camera" type="button" aria-label="Open prescription camera"
            onClick={() => fileInput.current.click()}><img src="/pictograms/camera_scan.svg" alt="" width="82" height="82" /></button>
          <button className="patient-button patient-speaker" type="button" aria-label="Play scan prompt" onClick={onSpeak}>
            <img src="/pictograms/speaker_play.svg" alt="" width="31" height="31" />
          </button>
        </>
      )}
      {failed && <div role="alert" className="patient-warning"><RotateCcw size={23} aria-hidden="true" />
        <span className="sr-only">The photo could not be used. Try again with a supported image and a network connection.</span>
      </div>}
    </section>
  );
}
