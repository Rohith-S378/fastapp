import React, { useEffect, useRef, useState } from 'react';
import QRCode from 'qrcode';
import { ArrowLeft, BadgeCheck, CloudUpload, Volume2 } from 'lucide-react';
import { api } from '../../shared/api.js';
import { claimCredentials } from '../../pharmacist/claimCredentials.js';

export default function PendingQRScreen({ result, onStatus, onBack, onSpeak }) {
  const [qr, setQr] = useState(null);
  const [offline, setOffline] = useState(false);
  const [receipt, setReceipt] = useState(() => Boolean(result.claim_token));
  const handleStatus = useRef(onStatus);
  useEffect(() => { handleStatus.current = onStatus; }, [onStatus]);
  useEffect(() => {
    if (!receipt) return;
    const timer = setTimeout(() => setReceipt(false), 2200);
    return () => clearTimeout(timer);
  }, [receipt]);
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

  if (receipt) return (
    <section className="patient-stage patient-receipt" aria-label="Prescription photo received">
      <span className="sr-only" role="status">Photo sent for pharmacist review.</span>
      <div className="patient-intake-art patient-receipt-art" aria-hidden="true"><BadgeCheck strokeWidth={1.35} /></div>
      <button className="patient-button patient-speaker receipt-continue" type="button" aria-label="Continue to pharmacist QR"
        onClick={() => setReceipt(false)}><CloudUpload size={44} aria-hidden="true" /></button>
    </section>
  );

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
