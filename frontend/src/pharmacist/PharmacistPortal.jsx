import React, { useEffect, useRef, useState } from 'react';
import { Cross, FileSearch, ScanLine } from 'lucide-react';
import ClaimPage from './pages/ClaimPage.jsx';
import ReviewTriagePage from './pages/ReviewTriagePage.jsx';
import { claimDemo, demoCredentials } from './demoClaim.js';
import './portal.css';

export default function PharmacistPortal({ claimPrescription = claimDemo }) {
  const [review, setReview] = useState(null);
  const visitedReview = useRef(false);
  const isDemo = claimPrescription === claimDemo;

  useEffect(() => {
    if (review) {
      visitedReview.current = true;
      document.getElementById('review-title')?.focus();
    } else if (visitedReview.current) {
      document.getElementById('claim-title')?.focus();
    }
  }, [review]);

  async function openReview(credentials) {
    const data = await claimPrescription(credentials);
    if (!Array.isArray(data?.medicines)) throw new Error('Invalid prescription review');
    setReview({ ...data, rx_id: data.rx_id || credentials.rx_id });
  }

  return (
    <div className="pharmacist-portal">
      <div className="portal-rail">
        <div className="portal-brand">
          <span className="brand-icon"><Cross size={19} aria-hidden="true" /></span>
          <div>
            <span className="portal-wordmark">MAATRA</span>
            <span className="portal-role">Pharmacist portal</span>
          </div>
        </div>
        <nav className="portal-steps" aria-label="Prescription workflow">
          {review
            ? <button className="portal-step" type="button" onClick={() => setReview(null)} aria-label="Back to claim">
                <ScanLine size={17} aria-hidden="true" /> Claim
              </button>
            : <span className="portal-step" aria-current="step"><ScanLine size={17} aria-hidden="true" /> Claim</span>}
          <span className="portal-step" aria-current={review ? 'step' : undefined}>
            <FileSearch size={17} aria-hidden="true" /> Review
          </span>
        </nav>
        {isDemo && <p className="preview-label">Demo mode</p>}
      </div>
      <main className="portal-main">
        {review
          ? <ReviewTriagePage review={review} />
          : <ClaimPage onClaim={openReview} demoCredentials={isDemo ? demoCredentials : null} />}
      </main>
    </div>
  );
}
