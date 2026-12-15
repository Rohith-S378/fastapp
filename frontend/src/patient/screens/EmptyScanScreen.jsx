import React, { useEffect, useRef, useState } from 'react';
import { ArrowUpFromLine, Camera, FileText, Image, LoaderCircle, RotateCcw, Scan, Volume2, X } from 'lucide-react';
import prompts from '../../../../shared/catalog/audio_manifest.json';

const consent = prompts.clips.find((clip) => clip.clip_id === 'patient_consent');
const accept = 'image/jpeg,image/png,image/webp';

function PhotoPreview({ photo, language, sending, onRetake, onSend, onSpeak }) {
  const [url, setUrl] = useState(null);
  const [status, setStatus] = useState('loading');

  useEffect(() => {
    const objectUrl = URL.createObjectURL(photo);
    setUrl(objectUrl);
    setStatus('loading');
    return () => URL.revokeObjectURL(objectUrl);
  }, [photo]);

  return <>
    <div className="patient-photo" aria-busy={status === 'loading'}>
      {url && status !== 'unreadable' && <img src={url} alt="Captured prescription"
        onLoad={() => setStatus('ready')} onError={() => setStatus('unreadable')} />}
      {status === 'unreadable' && <div className="patient-warning" role="alert">
        <RotateCcw size={25} aria-hidden="true" />
        <span className="sr-only">This photo could not be opened. Retake the photo or choose another image.</span>
      </div>}
    </div>
    <p className="sr-only" id="photo-consent" lang={language}>{consent[language]}</p>
    <button className="patient-button patient-speaker" type="button" aria-label="Play upload consent"
      disabled={sending} onClick={onSpeak}><Volume2 size={32} aria-hidden="true" /></button>
    <div className="patient-action-pair" aria-busy={sending}>
      <button className="patient-button patient-retake" type="button" aria-label="Retake prescription photo"
        disabled={sending} onClick={onRetake}><X size={38} aria-hidden="true" /></button>
      <button className="patient-button patient-primary" type="button" aria-label="Agree and send photo"
        aria-describedby="photo-consent" disabled={sending || status !== 'ready'} onClick={onSend}>
        {sending ? <LoaderCircle size={34} aria-hidden="true" /> : <ArrowUpFromLine size={36} aria-hidden="true" />}
      </button>
    </div>
    {sending && <span className="sr-only" role="status">Sending prescription photo.</span>}
  </>;
}

export default function EmptyScanScreen({ language, photo, sending, failed, onSelect, onRetake, onSend, onSpeak }) {
  const camera = useRef(null);
  const gallery = useRef(null);

  function select(event) {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = '';
    if (file) onSelect(file);
  }

  return (
    <section className="patient-stage" aria-label={photo ? 'Confirm prescription upload' : 'Scan prescription'}>
      <input ref={camera} aria-label="Prescription photo" type="file" accept={accept} capture="environment" hidden onChange={select} />
      <input ref={gallery} aria-label="Prescription image from gallery" type="file" accept={accept} hidden onChange={select} />
      {photo ? <PhotoPreview photo={photo} language={language} sending={sending} onRetake={onRetake} onSend={onSend} onSpeak={onSpeak} /> : <>
        <div className="patient-intake-art patient-scan-art" aria-hidden="true">
          <Scan strokeWidth={1.1} />
          <FileText strokeWidth={1.15} />
        </div>
        <button className="patient-button patient-speaker" type="button" aria-label="Play scan prompt" onClick={onSpeak}>
          <Volume2 size={32} aria-hidden="true" />
        </button>
        <div className="patient-action-pair">
          <button className="patient-button patient-primary" type="button" aria-label="Open prescription camera" onClick={() => camera.current.click()}>
            <Camera size={38} aria-hidden="true" />
          </button>
          <button className="patient-button" type="button" aria-label="Open prescription gallery" onClick={() => gallery.current.click()}>
            <Image size={38} aria-hidden="true" />
          </button>
        </div>
      </>}
      {failed && <div role="alert" className="patient-warning"><RotateCcw size={23} aria-hidden="true" />
        <span className="sr-only">The photo could not be used. Try again with a supported image and a network connection.</span>
      </div>}
    </section>
  );
}
