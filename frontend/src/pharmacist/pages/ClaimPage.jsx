import React, { useCallback, useState } from 'react';
import { ArrowRight, FlaskConical, QrCode } from 'lucide-react';
import ClaimScanner from '../components/ClaimScanner.jsx';
import { claimCredentials, parseClaimQr } from '../claimCredentials.js';

export default function ClaimPage({ onClaim, demoCredentials }) {
  const [rxId, setRxId] = useState('');
  const [token, setToken] = useState('');
  const [scanning, setScanning] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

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
      await onClaim(credentials);
    } catch {
      setError('Could not open the prescription. Check the claim details and try again.');
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="claim-layout" aria-labelledby="claim-title">
      <div className="claim-intro">
        <h1 id="claim-title">Claim a prescription</h1>
        <p>Scan the patient’s claim QR code or enter the claim details to open the prescription for pharmacist review.</p>
        {demoCredentials && (
          <button className="secondary-button" type="button" disabled={pending} onClick={() => submit(demoCredentials)}>
            <FlaskConical aria-hidden="true" size={18} /> Open demo prescription
          </button>
        )}
      </div>
      <div className="claim-card">
        <button className="scan-button" type="button" aria-expanded={scanning} disabled={pending}
          onClick={() => { setScanning(!scanning); setError(''); setNotice(''); }}>
          <span className="scan-icon"><QrCode aria-hidden="true" size={23} /></span>
          <span>{scanning ? 'Close camera' : 'Scan claim QR code'}</span>
        </button>
        {scanning && <ClaimScanner onScan={receiveScan} />}
        <div className="claim-divider"><span>or enter details</span></div>
        <form onSubmit={(event) => { event.preventDefault(); submit(claimCredentials(rxId, token)); }}>
          <label className="field-label" htmlFor="rx-id">Prescription ID</label>
          <input id="rx-id" value={rxId} onChange={(event) => setRxId(event.target.value)} maxLength={128}
            autoComplete="off" autoCapitalize="none" spellCheck={false} required disabled={pending} />
          <label className="field-label" htmlFor="claim-token">Claim token</label>
          <input id="claim-token" type="password" value={token} onChange={(event) => setToken(event.target.value)}
            maxLength={128} autoComplete="off" required disabled={pending} />
          {error && <p className="inline-error" role="alert">{error}</p>}
          {notice && <p className="inline-notice" role="status">{notice}</p>}
          <button className="primary-button" type="submit" disabled={pending}>
            {pending ? 'Opening review…' : 'Open review'} <ArrowRight size={18} aria-hidden="true" />
          </button>
        </form>
      </div>
    </section>
  );
}
