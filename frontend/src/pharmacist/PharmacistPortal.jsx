import React, { useEffect, useRef, useState } from 'react';
import { Cross, FileSearch, ListChecks, ScanLine } from 'lucide-react';
import ClaimPage from './pages/ClaimPage.jsx';
import MedicineCountPage from './pages/MedicineCountPage.jsx';
import ReviewTriagePage from './pages/ReviewTriagePage.jsx';
import { claimDemo, demoCredentials } from './demoClaim.js';
import './portal.css';

export default function PharmacistPortal({ claimPrescription = claimDemo, isDemo = claimPrescription === claimDemo }) {
  const [review, setReview] = useState(null);
  const [countVerified, setCountVerified] = useState(false);
  const main = useRef(null);
  const startedClaim = useRef(false);
  const step = review ? (countVerified ? 'review' : 'count') : 'claim';

  useEffect(() => {
    if (step === 'count') startedClaim.current = true;
    if (step !== 'review' && startedClaim.current) {
      main.current?.querySelector('h1')?.focus();
    }
  }, [step]);

  async function openReview(credentials) {
    const data = await claimPrescription(credentials);
    if (data?.rx_id !== credentials.rx_id || !Array.isArray(data.medicines) || !data.medicines.length) {
      throw new Error('Invalid prescription review');
    }
    const rowNumbers = new Set();
    for (const row of data.medicines) {
      if (!Number.isSafeInteger(row?.row_number) || row.row_number < 1 || rowNumbers.has(row.row_number)
        || (row.crop_base64 !== null && typeof row.crop_base64 !== 'string')
        || typeof row.requires_blind_entry !== 'boolean'
        || !Array.isArray(row.triage_flags) || row.triage_flags.some((flag) => typeof flag !== 'string')
        || new Set(row.triage_flags).size !== row.triage_flags.length
        || [row.brand, row.name, row.catalog_id].some((value) => value != null && typeof value !== 'string')) {
        throw new Error('Invalid prescription review row');
      }
      rowNumbers.add(row.row_number);
    }
    setReview(data);
  }

  function startAnotherClaim() {
    setReview(null);
    setCountVerified(false);
  }

  return (
    <div className="pharmacist-portal">
      <header className="portal-header">
        <div className="portal-header-inner">
          <div className="portal-brand">
            <span className="brand-icon"><Cross size={18} aria-hidden="true" /></span>
            <div>
              <span className="portal-wordmark">MAATRA</span>
              <span className="portal-role">Pharmacist portal</span>
            </div>
          </div>
          <nav className="portal-steps" aria-label="Prescription workflow">
            {review
              ? <button className="portal-step" type="button" onClick={startAnotherClaim} aria-label="Back to claim">
                  <ScanLine size={16} aria-hidden="true" /> Claim
                </button>
              : <span className="portal-step" aria-current="step"><ScanLine size={16} aria-hidden="true" /> Claim</span>}
            <span className="portal-step" aria-current={step === 'count' ? 'step' : undefined}>
              <ListChecks size={16} aria-hidden="true" /> Count
            </span>
            <span className="portal-step" aria-current={step === 'review' ? 'step' : undefined}>
              <FileSearch size={16} aria-hidden="true" /> Review
            </span>
          </nav>
          {isDemo && <span className="preview-label">Demo mode</span>}
        </div>
      </header>
      <main className="portal-main" ref={main}>
        {step === 'claim' && <ClaimPage onClaim={openReview} demoCredentials={isDemo ? demoCredentials : null} />}
        {step === 'count' && (
          <MedicineCountPage rxId={review.rx_id} expectedCount={review.medicines.length} onVerified={() => setCountVerified(true)} />
        )}
        {step === 'review' && <ReviewTriagePage review={review} />}
      </main>
    </div>
  );
}
