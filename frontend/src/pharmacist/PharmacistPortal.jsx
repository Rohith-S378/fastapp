import React, { useEffect, useRef, useState } from 'react';
import { FileSearch, ListChecks, ScanLine } from 'lucide-react';
import BrandMark from '../shared/BrandMark.jsx';
import ClaimPage from './pages/ClaimPage.jsx';
import MedicineCountPage from './pages/MedicineCountPage.jsx';
import ReviewTriagePage from './pages/ReviewTriagePage.jsx';
import SignedReviewPage from './pages/SignedReviewPage.jsx';
import { claimDemo, demoCredentials } from './demoClaim.js';
import { verifyPlan } from '../shared/verifyPlan.js';
import { claimCredentials } from './claimCredentials.js';
import './portal.css';

export default function PharmacistPortal({ claimPrescription = claimDemo, isDemo = claimPrescription === claimDemo,
  approvePrescription, getMedicineReference, searchMedicineDataset, downloadCard, downloadStickers, signingPublicKey }) {
  const [session, setSession] = useState(null);
  const { review, count, signed, rejected } = session ?? {};
  const main = useRef(null);
  const startedClaim = useRef(false);
  const handoff = claimCredentials(new URLSearchParams(window.location.search).get('rx_id'),
    new URLSearchParams(window.location.search).get('claim_token'));
  const flagged = review && ['flagged_conflict', 'flagged_out_of_scope', 'needs_manual_review'].includes(review.upload_status);
  const step = review ? (signed ? 'signed' : rejected ? 'rejected' : count || flagged || !review.medicines.length ? 'review' : 'count') : 'claim';

  useEffect(() => {
    if (review) startedClaim.current = true;
    if (step !== 'review' && startedClaim.current) {
      main.current?.querySelector('h1')?.focus();
    }
  }, [review, step]);

  async function openReview(credentials, reviewerKey) {
    const data = await claimPrescription(credentials, { reviewerKey });
    if (data?.rx_id !== credentials.rx_id || !Array.isArray(data.medicines)
      || (!data.medicines.length && !data.review_flags?.length)) {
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
    setSession({ review: data, credentials, reviewerKey });
  }

  async function signReview(medicines) {
    const result = await approvePrescription({ ...session.credentials, medicine_count: count, medicines }, { reviewerKey: session.reviewerKey });
    if (result?.status !== undefined && result.status !== 'approved') throw new Error('Approval was not confirmed');
    const plan = await verifyPlan(result, signingPublicKey);
    if (!Array.isArray(plan?.medicines) || !plan.medicines.length || plan.status === 'rejected' || plan.status === 'stopped') {
      throw new Error('Invalid approved plan');
    }
    const surplus = Array.isArray(result.surplus) ? result.surplus.filter((entry) =>
      Number.isSafeInteger(entry?.row_number) && entry.row_number > 0 &&
      Number.isSafeInteger(entry.required) && entry.required > 0 &&
      Number.isSafeInteger(entry.dispensed) && entry.dispensed > entry.required) : [];
    setSession((current) => current === session ? { ...current, signed: { medicines: plan.medicines, surplus } } : current);
  }

  async function rejectReview() {
    const result = await approvePrescription({ ...session.credentials, action: 'rejected' }, { reviewerKey: session.reviewerKey });
    if (result?.status !== 'rejected') throw new Error('Rejection was not confirmed');
    setSession((current) => current === session ? { ...current, rejected: true } : current);
  }

  return (
    <div className="pharmacist-portal">
      <header className="portal-header">
        <div className="portal-header-inner">
          <div className="portal-brand">
            <BrandMark />
            <div>
              <span className="portal-wordmark">MAATRA</span>
              <span className="portal-role">Pharmacist portal</span>
            </div>
          </div>
          <nav className="portal-steps" aria-label="Prescription workflow">
            {review
              ? <button className="portal-step" type="button" onClick={() => setSession(null)} aria-label="Back to claim">
                  <ScanLine size={16} aria-hidden="true" /> Claim
                </button>
              : <span className="portal-step" aria-current="step"><ScanLine size={16} aria-hidden="true" /> Claim</span>}
            <span className="portal-step" aria-current={step === 'count' ? 'step' : undefined}>
              <ListChecks size={16} aria-hidden="true" /> Count
            </span>
            <span className="portal-step" aria-current={['review', 'signed', 'rejected'].includes(step) ? 'step' : undefined}>
              <FileSearch size={16} aria-hidden="true" /> Review
            </span>
          </nav>
          {isDemo && <span className="preview-label">Demo mode</span>}
        </div>
      </header>
      <main className={`portal-main${step === 'review' ? ' portal-main-review' : ''}`} ref={main}>
        {step === 'claim' && <ClaimPage onClaim={openReview} initialCredentials={handoff} demoCredentials={isDemo ? demoCredentials : null}
          cleanDemoCredentials={isDemo && approvePrescription ? { rx_id: 'rx_upload_clean_001', claim_token: demoCredentials.claim_token } : null}
          requireAccessKey={!isDemo} />}
        {step === 'count' && (
          <MedicineCountPage rxId={review.rx_id} expectedCount={review.medicines.length}
            onVerified={(verified) => setSession({ ...session, count: verified })} />
        )}
        {step === 'review' && <ReviewTriagePage review={review} countVerified={Boolean(count)}
          onApprove={approvePrescription ? signReview : null}
          onReject={approvePrescription ? rejectReview : null}
          searchDataset={searchMedicineDataset && ((name, { signal }) =>
            searchMedicineDataset(name, { signal, reviewerKey: session.reviewerKey }))}
          loadReference={getMedicineReference && ((catalogId, { signal }) =>
            getMedicineReference(catalogId, { signal, reviewerKey: session.reviewerKey }))} />}
        {step === 'rejected' && <section className="review-layout" aria-labelledby="rejected-title">
          <header className="page-heading"><div>
            <h1 id="rejected-title" tabIndex={-1}>Prescription rejected</h1>
            <p>The patient will see that the prescription needs review.</p>
          </div></header>
        </section>}
        {step === 'signed' && <SignedReviewPage rxId={review.rx_id} medicines={signed.medicines} surplus={signed.surplus} isDemo={isDemo}
          onNewPrescription={() => setSession(null)}
          downloadCard={() => downloadCard(review.rx_id, { reviewerKey: session.reviewerKey })}
          downloadStickers={() => downloadStickers(review.rx_id, { reviewerKey: session.reviewerKey })} />}
      </main>
    </div>
  );
}
