import React, { useEffect, useState } from 'react';
import { Download, ScanLine, ShieldCheck } from 'lucide-react';
import QRCode from 'qrcode';
import pictograms from '../../../../shared/catalog/identity_and_pictograms.json';

const identities = new Map(pictograms.identities.map((identity) => [identity.identity_id, identity]));

export default function SignedReviewPage({ rxId, medicines, surplus, isDemo, downloadCard, downloadStickers, onNewPrescription }) {
  const [qr, setQr] = useState(null);
  const [qrFailed, setQrFailed] = useState(false);
  const [error, setError] = useState('');
  const [pending, setPending] = useState('');
  const url = new URL('/', window.location.origin);
  url.searchParams.set('rx', rxId);
  const patientUrl = url.toString();
  useEffect(() => {
    let alive = true;
    QRCode.toDataURL(patientUrl, { width: 360, margin: 4 }).then((value) => {
      if (alive) setQr(value);
    }).catch(() => { if (alive) setQrFailed(true); });
    return () => { alive = false; };
  }, [patientUrl]);

  async function download(load, filename) {
    if (pending) return;
    setError('');
    setPending(filename);
    try {
      const blob = await load();
      const href = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = href;
      link.download = filename;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(href), 60_000);
    } catch (failure) {
      setError(failure.status ? failure.message : 'The PDF download could not be completed.');
    } finally { setPending(''); }
  }

  return <section className="review-layout" aria-labelledby="review-title">
    <header className="page-heading"><div>
      <h1 id="review-title" tabIndex={-1}>Prescription signed</h1>
      <p className="prescription-id">{rxId}</p>
    </div><span className="count-verified signed-status"><ShieldCheck size={17} aria-hidden="true" /> {isDemo ? 'Demo signature verified' : 'Signature verified'}</span>
      {isDemo && <p className="field-feedback">The demo uses a pre-signed sample plan and sample PDFs.</p>}
    </header>
    <div className="signed-panel">
      <div className="signed-return">
        <h2>Return to the patient</h2>
        {qr ? <img className="return-qr" src={qr} width="180" height="180" alt="Return QR for the patient" />
          : <p className={qrFailed ? 'inline-error' : 'field-feedback'} role="status">
            {qrFailed ? 'Could not generate the return QR. Use the patient link below.' : 'Preparing return QR…'}
          </p>}
        <a className="secondary-button" href={patientUrl} target="_blank" rel="noreferrer">Open patient link</a>
      </div>
      <div>
        <h2 id="signed-identities-title">Assigned medicine identities</h2>
        <ol className="signed-identities" aria-labelledby="signed-identities-title">
          {medicines.map((med, index) => {
            const identity = identities.get(med?.identity_id);
            return (
              <li key={index}>
                {identity && <img src={`${import.meta.env.BASE_URL}pictograms/${identity.badge_svg}`} width="30" height="30" alt="" />}
                <span><strong>Medicine {index + 1}</strong> {identity
                  ? `${identity.color_name} ${identity.shape_name}` : 'Assigned identity unavailable'}</span>
              </li>
            );
          })}
        </ol>
        <h2>Print materials</h2>
        <div className="print-actions" aria-busy={Boolean(pending)}>
          <button className="secondary-button" type="button" disabled={Boolean(pending)} onClick={() => download(downloadCard, 'maatra-card.pdf')}>
            <Download size={16} aria-hidden="true" /> {pending === 'maatra-card.pdf' ? 'Downloading card…' : 'Download card'}
          </button>
          <button className="secondary-button" type="button" disabled={Boolean(pending)} onClick={() => download(downloadStickers, 'maatra-stickers.pdf')}>
            <Download size={16} aria-hidden="true" /> {pending === 'maatra-stickers.pdf' ? 'Downloading stickers…' : 'Download stickers'}
          </button>
        </div>
        {surplus.length > 0 && (
          <div className="signed-surplus">
            <h2>Surplus recorded by the server</h2>
            <ul>{surplus.map(({ row_number, dispensed, required }) => (
              <li key={row_number}>Source row {row_number} · {dispensed} dispensed · {required} required</li>
            ))}</ul>
          </div>
        )}
        {error && <p className="inline-error" role="alert">{error}</p>}
      </div>
    </div>
    <div className="signed-footer">
      <button className="primary-button" type="button" onClick={onNewPrescription}>
        <ScanLine size={18} aria-hidden="true" /> New prescription
      </button>
    </div>
  </section>;
}
