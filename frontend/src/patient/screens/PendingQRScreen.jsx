import React, { useEffect, useRef, useState } from 'react';
import QRCode from 'qrcode';
import { ArrowLeft, Volume2 } from 'lucide-react';
import { api } from '../../shared/api.js';
import { claimCredentials } from '../../pharmacist/claimCredentials.js';

export default function PendingQRScreen({ result, onStatus, onBack, onSpeak }) {
  const [qr, setQr] = useState(null);
  const [offline, setOffline] = useState(false);
  const handleStatus = useRef(onStatus);
  useEffect(() => { handleStatus.current = onStatus; }, [onStatus]);
  useEffect(() => {
    let active = true;
    const credentials = claimCredentials(result.rx_id, result.claim_token);
    if (credentials) {
      const handoff = new URL('/pharmacist', window.location.origin);
      handoff.search = new URLSearchParams(credentials).toString();
      QRCode.toDataURL(handoff.toString(), { errorCorrectionLevel: 'M', margin: 4, width: 420 })
        .then((image) => { if (active) setQr(image); }).catch(() => { if (active) setQr(null); });
    }
    return () => { active = false; };
  }, [result]);

  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function poll() {
      try {
        const status = await api.getPrescriptionStatus(result.rx_id, result.patient_token, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setOffline(false);
        if (['signed', 'approved', 'rejected', 'stopped'].includes(status.status)) { handleStatus.current(status); return; }
      } catch {
        if (controller.signal.aborted) return;
        setOffline(true);
      }
      timer = setTimeout(poll, 3000);
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [result]);

  return (
    <section className="patient-stage" aria-label={result.claim_token ? 'Prescription claim QR' : 'Checking signed prescription'}>
      <img src="/pictograms/pharmacist_help.svg" width="62" height="62" alt="" />
      {qr && <img className="patient-qr" src={qr} alt="Claim QR for the pharmacist" width="210" height="210" />}
      {offline && <span className="sr-only" role="status">Waiting for a connection to check the prescription.</span>}
      <div className="patient-actions">
        <button className="patient-button" type="button" aria-label="Return to scan" onClick={onBack}><ArrowLeft size={28} aria-hidden="true" /></button>
        <button className="patient-button patient-speaker" type="button" aria-label="Replay audio" onClick={onSpeak}><Volume2 size={28} aria-hidden="true" /></button>
      </div>
    </section>
  );
}
