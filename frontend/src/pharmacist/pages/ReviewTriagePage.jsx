import React, { useEffect, useId, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, Check, FileText, Maximize2, ShieldAlert, TriangleAlert, X } from 'lucide-react';
import ApprovalFields from '../components/ApprovalFields.jsx';
import DrugAutocomplete from '../components/DrugAutocomplete.jsx';
import { checkDraft, makeDraft } from '../reviewDraft.js';

const FLAG_LABELS = {
  CONFLICT_DETECTED: 'Conflicting directions',
  OUT_OF_SCOPE_SYRUP: 'Syrup outside supported scope',
  OUT_OF_SCOPE_SCHEDULE: 'Unsupported schedule',
  OUT_OF_SCOPE_FORM: 'Unsupported medicine form',
  UNVERIFIED_SCHEDULE: 'Schedule needs verification',
  UNVERIFIED_FOOD_RULE: 'Food instructions need verification',
  UNVERIFIED_DURATION: 'Duration needs verification',
  UNVERIFIED_CATALOG_ENTRY: 'Catalogue match needs verification',
  MISSING_MEDICINE_CROP: 'Prescription crop unavailable',
  SECONDARY_CONFLICT_DETECTED: 'Secondary check found contradictory directions',
  SECONDARY_OUT_OF_SCOPE_ESCALATE: 'Secondary check flagged an unsupported instruction',
  SECONDARY_TRIAGE_UNAVAILABLE: 'Secondary check unavailable',
  EXTRACTION_FAILED: 'The prescription could not be read automatically',
  PRESCRIPTION_NOT_RECOGNIZED: 'The image could not be identified as a prescription',
  NO_MEDICINE_ROWS: 'No medicine rows could be read',
};
const ADAPTION_REASONS = {
  FIXED_DAILY: 'Fixed daily directions',
  CONTRADICTORY_DIRECTIONS: 'Contradictory directions',
  UNSUPPORTED_FORM: 'Unsupported dosage form',
  UNSUPPORTED_SCHEDULE: 'Unsupported schedule',
  UNREADABLE_DIRECTIONS: 'Unreadable directions',
};

function isBlockingFlag(flag) {
  return flag !== 'SECONDARY_TRIAGE_UNAVAILABLE';
}

function priority(row) {
  if (row.triage_flags.some(isBlockingFlag)) return 2;
  return row.triage_flags.length || row.requires_blind_entry ? 1 : 0;
}

function PrescriptionCrop({ crop, name, original = false }) {
  const [failed, setFailed] = useState(false);
  const dialog = useRef(null);
  const titleId = useId();
  const valid = typeof crop === 'string' && /^[A-Za-z0-9+/]+={0,2}$/.test(crop);
  if (!valid || failed) return <p className="missing-crop"><FileText size={18} aria-hidden="true" /> Crop unavailable</p>;

  const src = `data:image/jpeg;base64,${crop}`;
  const alt = original ? 'Original uploaded prescription' : `Prescription crop for ${name}`;
  return (
    <>
      <button className="crop-button" type="button" onClick={() => dialog.current.showModal()} aria-haspopup="dialog">
        <img className="medicine-crop" src={src} alt={alt} onError={() => setFailed(true)} />
        <span><Maximize2 size={15} aria-hidden="true" /> {original ? 'Enlarge original' : 'Enlarge crop'}</span>
      </button>
      <dialog className="crop-dialog" ref={dialog} aria-labelledby={titleId}>
        <header className="crop-dialog-heading">
          <h2 id={titleId}>{alt}</h2>
          <form method="dialog"><button className="text-button" type="submit" aria-label="Close image"><X size={20} aria-hidden="true" /></button></form>
        </header>
        <img className="medicine-crop" src={src} alt={alt} loading="lazy" />
      </dialog>
    </>
  );
}

export default function ReviewTriagePage({ review, countVerified, onApprove, onReject }) {
  const [index, setIndex] = useState(0);
  const [catalogueDrafts, setCatalogueDrafts] = useState({});
  const [drafts, setDrafts] = useState(() => Object.fromEntries(review.medicines.map((row) => [row.row_number, makeDraft(row)])));
  const [error, setError] = useState('');
  const [pending, setPending] = useState('');
  const heading = useRef(null);
  const rows = review.medicines.toSorted((left, right) => priority(right) - priority(left));
  const flagged = rows.filter((row) => row.triage_flags.length > 0).length;
  const row = rows[index];
  const name = row?.brand || row?.name || `Medicine line ${row?.row_number}`;
  const reviewFlags = review.review_flags ?? [];
  const adaption = row?.adaption_triage;
  const blocked = !row || reviewFlags.some(isBlockingFlag) ||
    rows.some((item) => item.triage_flags.some(isBlockingFlag) || !item.crop_base64);
  const checks = Object.fromEntries(rows.map((item) => [item.row_number, checkDraft(drafts[item.row_number], item.row_number)]));
  const payload = rows.map((item) => checks[item.row_number].payload);

  useEffect(() => { heading.current?.focus(); }, [index]);

  function changeCatalogue(draft) {
    setCatalogueDrafts((previous) => ({ ...previous, [row.row_number]: draft }));
    setDrafts((previous) => ({
      ...previous, [row.row_number]: { ...previous[row.row_number], catalog_id: draft.catalogId ?? '', confirmed: false },
    }));
  }

  async function submit(action) {
    setError('');
    setPending(action);
    try {
      if (action === 'approve') await onApprove(payload);
      else await onReject();
    } catch (failure) {
      setError(failure.status ? failure.message : 'Could not complete the review. Check the server and try again.');
    } finally {
      setPending('');
    }
  }

  return (
    <section className="review-layout" aria-labelledby="review-title">
      <header className="page-heading review-heading">
        <div>
          <p className="prescription-id">{review.rx_id}</p>
          <h1 id="review-title" ref={heading} tabIndex={-1}>
            {row ? `Medicine ${index + 1} of ${rows.length}` : 'Manual prescription review'}
          </h1>
        </div>
        <div className="review-counts">
          {countVerified && <span className="count-verified"><Check size={16} aria-hidden="true" /> Count verified</span>}
          {flagged > 0 && <span className="count-flagged"><TriangleAlert size={16} aria-hidden="true" /> {flagged} flagged</span>}
        </div>
      </header>
      {reviewFlags.length > 0 && (
        <ul className="flags" aria-label="Prescription flags">
          {reviewFlags.map((flag) => <li key={flag} className="flag-block">{FLAG_LABELS[flag] ?? flag}</li>)}
        </ul>
      )}
      {review.review_image_base64 && <div className="evidence-crop">
        <h2>Original uploaded prescription</h2>
        <PrescriptionCrop crop={review.review_image_base64} original />
      </div>}
      {row && <div className="review-workspace" inert={Boolean(pending)}>
        <nav className="medicine-queue" aria-label="Medicine queue">
          <h2>Medicine queue</h2>
          <ol>
            {rows.map((item, position) => (
              <li key={item.row_number}>
                <button type="button" aria-current={position === index ? 'step' : undefined} onClick={() => setIndex(position)}>
                  <span>Source row {item.row_number}{item.triage_flags.length > 0 && ' · Flagged'}</span>
                  <strong>{item.brand || item.name || `Medicine line ${item.row_number}`}</strong>
                </button>
              </li>
            ))}
          </ol>
        </nav>
        <article className="evidence-row" key={row.row_number} aria-labelledby="medicine-title">
          <header className="medicine-heading">
            <h2 id="medicine-title">{name}</h2>
            <span>Source row {row.row_number}</span>
          </header>
          <div className="evidence-crop">
            <h3>Original prescription crop</h3>
            <PrescriptionCrop crop={row.crop_base64} name={name} />
          </div>
          <div className="evidence-review">
            {row.triage_flags.length > 0 && (
              <ul className="flags" aria-label="Safety flags">
                {row.triage_flags.map((flag) => (
                  <li key={flag} className={isBlockingFlag(flag) ? 'flag-block' : 'flag-review'}>
                    <TriangleAlert size={16} aria-hidden="true" /> <span>{FLAG_LABELS[flag] ?? flag}<code>{flag}</code></span>
                  </li>
                ))}
              </ul>
            )}
            {adaption?.status === 'classified' && (
              <p className="field-feedback">Adaption reported {adaption.reason ? ADAPTION_REASONS[adaption.reason] : adaption.label}.</p>
            )}
            {row.requires_blind_entry && (!onApprove || blocked) && (
              <p className="blind-entry"><ShieldAlert size={17} aria-hidden="true" /> Independent entry required</p>
            )}
            <DrugAutocomplete catalogId={row.catalog_id} draft={catalogueDrafts[row.row_number]} onDraftChange={changeCatalogue} />
            {onApprove && !blocked && <ApprovalFields draft={drafts[row.row_number]} check={checks[row.row_number]}
              blind={row.requires_blind_entry} onChange={(value) => setDrafts((previous) => ({ ...previous, [row.row_number]: value }))} />}
          </div>
          {rows.length > 1 && (
            <nav className="medicine-navigation" aria-label="Medicine navigation">
              <button className="secondary-button" type="button" disabled={index === 0} onClick={() => setIndex(index - 1)}>
                <ArrowLeft size={16} aria-hidden="true" /> Previous
              </button>
              <button className="secondary-button" type="button" disabled={index === rows.length - 1} onClick={() => setIndex(index + 1)}>
                Next <ArrowRight size={16} aria-hidden="true" />
              </button>
            </nav>
          )}
        </article>
      </div>}
      {onApprove && <div className="approval-footer">
        {blocked && <p role="alert" className="inline-error">This prescription has a safety flag or missing evidence that blocks approval.</p>}
        {error && <p role="alert" className="inline-error">{error}</p>}
        <button className="primary-button" type="button" onClick={() => submit('approve')}
          disabled={blocked || !countVerified || !!pending || payload.some((item) => !item)}>
          {pending === 'approve' ? 'Signing…' : 'Approve and sign'}
        </button>
        {onReject && <button className="secondary-button" type="button" onClick={() => submit('reject')} disabled={!!pending}>
          {pending === 'reject' ? 'Rejecting…' : 'Reject prescription'}
        </button>}
      </div>}
    </section>
  );
}
