import React, { useEffect, useRef, useState } from 'react';
import { Cross, FileSearch, ScanLine } from 'lucide-react';
import ClaimPage from './pages/ClaimPage.jsx';
import ReviewTriagePage from './pages/ReviewTriagePage.jsx';
import SignedReviewPage from './pages/SignedReviewPage.jsx';
import { claimDemo, demoCredentials } from './demoClaim.js';
import { verifyPlan } from '../shared/verifyPlan.js';
import './portal.css';

export default function PharmacistPortal({ claimPrescription = claimDemo, isDemo = claimPrescription === claimDemo,
  approvePrescription, downloadCard, downloadStickers, signingPublicKey }) {
  const [session, setSession] = useState(null);
  const { review, signed } = session ?? {};
  const visitedReview = useRef(false);

  useEffect(() => {
    if (review) {
      visitedReview.current = true;
      document.getElementById('review-title')?.focus();
    } else if (visitedReview.current) {
      document.getElementById('claim-title')?.focus();
    }
  }, [review, signed]);

  async function openReview(credentials, reviewerKey) {
    const data = await claimPrescription(credentials, { reviewerKey });
    if (!Array.isArray(data?.medicines)) throw new Error('Invalid prescription review');
    setSession({ credentials, reviewerKey, review: { ...data, rx_id: data.rx_id || credentials.rx_id } });
  }

  async function signReview(body) {
    const result = await approvePrescription({ ...session.credentials, ...body }, { reviewerKey: session.reviewerKey });
    await verifyPlan(result, signingPublicKey);
    setSession((current) => current === session ? { ...current, signed: result } : current);
  }

  function backToClaim() {
    setSession(null);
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
            ? <button className="portal-step" type="button" onClick={backToClaim} aria-label="Back to claim">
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
        {signed ? <SignedReviewPage rxId={review.rx_id} surplus={signed.surplus ?? []}
          downloadCard={() => downloadCard(review.rx_id, { reviewerKey: session.reviewerKey })}
          downloadStickers={() => downloadStickers(review.rx_id, { reviewerKey: session.reviewerKey })} />
          : review ? <ReviewTriagePage review={review} onApprove={approvePrescription ? signReview : null} />
          : <ClaimPage onClaim={openReview} demoCredentials={isDemo ? demoCredentials : null}
            cleanDemoCredentials={isDemo && approvePrescription ? { rx_id: 'rx_upload_clean_001', claim_token: demoCredentials.claim_token } : null}
            requireAccessKey={!isDemo} />}
      </main>
    </div>
  );
}
