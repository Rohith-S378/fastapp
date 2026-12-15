import React, { useCallback, useRef, useState } from 'react';
import { ArrowRight, FlaskConical, QrCode, X } from 'lucide-react';
import ClaimScanner from '../components/ClaimScanner.jsx';
import { claimCredentials, parseClaimQr } from '../claimCredentials.js';

export default function ClaimPage({ onClaim, initialCredentials, demoCredentials, cleanDemoCredentials, requireAccessKey }) {
  const [rxId, setRxId] = useState(initialCredentials?.rx_id ?? '');
  const [token, setToken] = useState(initialCredentials?.claim_token ?? '');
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
    setNotice('Claim details scanned. Select Continue to verify the count.');
    submitButton.current?.focus();
  }, []);

  async function submit(credentials, reviewerKey = '') {
    setError('');
    setNotice('');
    if (!credentials) {
      setError('Enter a valid prescription ID and claim token.');
      return;
    }
    setScanning(false);
    setPending(true);
    try {
      await onClaim(credentials, reviewerKey);
    } catch (failure) {
      setError(failure.status ? failure.message : 'Could not open the prescription. Check the claim details and try again.');
    } finally {
      setPending(false);
    }
  }

  function submitManual(event) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    submit(claimCredentials(fields.get('rx_id'), fields.get('claim_token')), (fields.get('reviewer_key') ?? '').trim());
  }

  return (
    <section className="claim-layout" aria-labelledby="claim-title">
      <header className="page-heading claim-heading">
        <h1 id="claim-title" tabIndex={-1}>Claim prescription</h1>
        <p>Scan the patient’s claim QR or enter the prescription ID and claim token.</p>
        {initialCredentials && <p className="inline-notice" role="status">Claim details loaded from the QR handoff. Enter your access key to continue.</p>}
      </header>
      <div className="claim-panel">
        <div className="scanner-section">
          <button className="primary-button scan-button" type="button" aria-expanded={scanning}
            aria-controls="claim-camera" disabled={pending}
            onClick={() => { setScanning(!scanning); setError(''); setNotice(''); }}>
            {scanning ? <X size={18} aria-hidden="true" /> : <QrCode size={18} aria-hidden="true" />}
            {scanning ? 'Close camera' : 'Scan claim QR'}
          </button>
          <div className={`scanner-stage${scanning ? ' is-active' : ''}`} id="claim-camera">
            {scanning ? <ClaimScanner onScan={receiveScan} /> : (
              <div className="scanner-idle" aria-hidden="true">
                <span className="scan-target"><QrCode size={49} strokeWidth={1.35} /></span>
                <span>Camera off</span>
              </div>
            )}
          </div>
        </div>
        <form className="claim-form" method="post" autoComplete="off" aria-busy={pending} onSubmit={submitManual}
          onInput={() => { setError(''); setNotice(''); }}>
          <h2>Or enter manually</h2>
          <label className="field-label" htmlFor="rx-id">Prescription ID</label>
          <input id="rx-id" name="rx_id" value={rxId} onChange={(event) => setRxId(event.target.value)} maxLength={128}
            placeholder="Enter prescription ID" autoComplete="off" autoCapitalize="none" spellCheck={false} required disabled={pending} />
          <label className="field-label" htmlFor="claim-token">Claim token</label>
          <input id="claim-token" name="claim_token" type="password" value={token} onChange={(event) => setToken(event.target.value)}
            placeholder="Enter claim token" maxLength={128} autoComplete="new-password" autoCapitalize="none" spellCheck={false}
            required disabled={pending} />
          {requireAccessKey && <>
            <label className="field-label" htmlFor="reviewer-key">Pharmacist access key</label>
            <input id="reviewer-key" name="reviewer_key" type="password" autoComplete="new-password"
              autoCapitalize="none" spellCheck={false} required disabled={pending} />
          </>}
          {error && <p className="inline-error" role="alert">{error}</p>}
          {notice && <p className="inline-notice" role="status">{notice}</p>}
          <button className="secondary-button" ref={submitButton} type="submit" disabled={pending}>
            {pending ? 'Claiming…' : 'Continue'} <ArrowRight size={17} aria-hidden="true" />
          </button>
        </form>
      </div>
      {demoCredentials && (
        <footer className="claim-footer" aria-label="Demo prescriptions">
          {cleanDemoCredentials && (
            <div className="claim-demo-option">
              <span id="clean-demo-label">Clean prescription</span>
              <button className="text-button" type="button" disabled={pending} aria-describedby="clean-demo-label"
                onClick={() => submit(cleanDemoCredentials)}>
                <FlaskConical aria-hidden="true" size={16} /> Open clean demo
              </button>
            </div>
          )}
          <div className="claim-demo-option">
            <span id="conflict-demo-label">Conflict and unsupported medicine</span>
            <button className="text-button" type="button" disabled={pending} aria-describedby="conflict-demo-label"
              onClick={() => submit(demoCredentials)}>
              <FlaskConical aria-hidden="true" size={16} /> Open demo prescription
            </button>
          </div>
        </footer>
      )}
    </section>
  );
}
