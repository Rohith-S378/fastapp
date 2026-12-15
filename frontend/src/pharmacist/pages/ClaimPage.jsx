import React, { useCallback, useRef, useState } from 'react';
import { ArrowRight, Camera, FlaskConical, QrCode, X } from 'lucide-react';
import ClaimScanner from '../components/ClaimScanner.jsx';
import { claimCredentials, parseClaimQr } from '../claimCredentials.js';

export default function ClaimPage({ onClaim, demoCredentials, cleanDemoCredentials, requireAccessKey }) {
  const [rxId, setRxId] = useState('');
  const [token, setToken] = useState('');
  const [reviewerKey, setReviewerKey] = useState('');
  const [scanning, setScanning] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const submitButton = useRef(null);

  const receiveScan = useCallback((value) => {
    setScanning(false);
    setNotice('');
    setError('');
    const credentials = parseClaimQr(value);
    if (!credentials) {
      setError('This QR code does not contain a MAATRA prescription ID and claim token.');
      return;
    }
    setRxId(credentials.rx_id);
    setToken(credentials.claim_token);
    setNotice('Claim details scanned. Select Open review to continue.');
    submitButton.current?.focus();
  }, []);

  async function submit(credentials) {
    setError('');
    setNotice('');
    if (!credentials) {
      setError('Enter a valid prescription ID and claim token.');
      return;
    }
    setScanning(false);
    setPending(true);
    try {
      await onClaim(credentials, reviewerKey.trim());
    } catch (failure) {
      setError(failure.status ? failure.message : 'Could not open the prescription. Check the claim details and try again.');
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="claim-layout" aria-labelledby="claim-title">
      <header className="page-heading claim-heading">
        <div>
          <h1 id="claim-title" tabIndex={-1}>Claim a prescription</h1>
          <p>Use the claim details from the patient’s MAATRA screen.</p>
        </div>
        {demoCredentials && <div className="claim-demo-buttons">
          <button className="secondary-button" type="button" disabled={pending} onClick={() => submit(demoCredentials)}>
            <FlaskConical aria-hidden="true" size={16} /> Open demo prescription
          </button>
          {cleanDemoCredentials && <button className="secondary-button" type="button" disabled={pending}
            onClick={() => submit(cleanDemoCredentials)}>Open clean demo</button>}
        </div>}
      </header>
      <div className="claim-panel">
        <section className="scanner-section" aria-labelledby="scan-title">
          <h2 id="scan-title">Scan a QR code</h2>
          <div className="scanner-stage" id="claim-camera">
            {scanning ? <ClaimScanner onScan={receiveScan} /> : (
              <div className="scanner-idle" aria-hidden="true">
                <span className="scan-target"><QrCode size={49} strokeWidth={1.35} /></span>
                <span>Camera off</span>
              </div>
            )}
          </div>
          <button className="secondary-button scan-button" type="button" aria-expanded={scanning}
            aria-controls="claim-camera" disabled={pending}
            onClick={() => { setScanning(!scanning); setError(''); setNotice(''); }}>
            {scanning ? <X size={17} aria-hidden="true" /> : <Camera size={17} aria-hidden="true" />}
            {scanning ? 'Close camera' : 'Scan claim QR code'}
          </button>
        </section>
        <form className="claim-form" aria-busy={pending} onSubmit={(event) => { event.preventDefault(); submit(claimCredentials(rxId, token)); }}>
          <h2>Enter claim details</h2>
          <label className="field-label" htmlFor="rx-id">Prescription ID</label>
          <input id="rx-id" value={rxId} onChange={(event) => setRxId(event.target.value)} maxLength={128}
            placeholder="Enter prescription ID" autoComplete="off" autoCapitalize="none" spellCheck={false} required disabled={pending} />
          <label className="field-label" htmlFor="claim-token">Claim token</label>
          <input id="claim-token" type="password" value={token} onChange={(event) => setToken(event.target.value)}
            placeholder="Enter claim token" maxLength={128} autoComplete="off" required disabled={pending} />
          {requireAccessKey && <>
            <label className="field-label" htmlFor="reviewer-key">Pharmacist access key</label>
            <input id="reviewer-key" type="password" value={reviewerKey} onChange={(event) => setReviewerKey(event.target.value)}
              autoComplete="off" required disabled={pending} />
          </>}
          {error && <p className="inline-error" role="alert">{error}</p>}
          {notice && <p className="inline-notice" role="status">{notice}</p>}
          <button className="primary-button" ref={submitButton} type="submit" disabled={pending}>
            {pending ? 'Opening review…' : 'Open review'} <ArrowRight size={18} aria-hidden="true" />
          </button>
        </form>
      </div>
    </section>
  );
}
