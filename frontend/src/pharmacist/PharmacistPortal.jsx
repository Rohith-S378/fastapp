import React, { useEffect, useState } from 'react';
import { Cross, ShieldCheck } from 'lucide-react';
import ClaimPage from './pages/ClaimPage.jsx';
import ReviewTriagePage from './pages/ReviewTriagePage.jsx';
import { claimDemo, demoCredentials } from './demoClaim.js';
import './portal.css';

export default function PharmacistPortal({ claimPrescription = claimDemo }) {
  const [review, setReview] = useState(null);
  const isDemo = claimPrescription === claimDemo;

  useEffect(() => {
    if (review) document.getElementById('review-title')?.focus();
  }, [review]);

  async function openReview(credentials) {
    const data = await claimPrescription(credentials);
    if (!Array.isArray(data?.medicines)) throw new Error('Invalid prescription review');
    setReview({ ...data, rx_id: data.rx_id || credentials.rx_id });
  }

  return (
    <div className="pharmacist-portal">
      <header className="portal-header">
        <div className="portal-header-inner">
          <div className="portal-brand">
            <span className="brand-icon"><Cross size={21} aria-hidden="true" /></span>
            <span className="portal-wordmark">MAATRA</span>
          </div>
          <div className="portal-role">
            <ShieldCheck size={18} aria-hidden="true" /> Pharmacist portal
            {isDemo && <span className="preview-label">Demo mode</span>}
          </div>
        </div>
      </header>
      <main className="portal-main">
        {review
          ? <ReviewTriagePage review={review} onBack={() => setReview(null)} />
          : <ClaimPage onClaim={openReview} demoCredentials={isDemo ? demoCredentials : null} />}
      </main>
    </div>
  );
}
