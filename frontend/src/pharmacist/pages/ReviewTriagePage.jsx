import React, { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, Check, FileText, Maximize2, ShieldAlert, TriangleAlert, X } from 'lucide-react';
import ApprovalFields from '../components/ApprovalFields.jsx';
import DrugAutocomplete from '../components/DrugAutocomplete.jsx';
import MedicineReference from '../components/MedicineReference.jsx';
import MedicineDatasetSearch from '../components/MedicineDatasetSearch.jsx';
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

const APPROVAL_ERRORS = {
  400: 'The server rejected this review. Check the entries against the original prescription before retrying.',
  401: 'The reviewer access key was not accepted. Your entries are still here.',
  403: 'The current reviewer is not authorized to approve this claim. Your entries are still here.',
  404: 'The server could not find this prescription. Your entries are still here.',
  409: 'This prescription is no longer open for approval. Check its status before retrying.',
  422: 'The server could not validate this review. Check the required fields before retrying.',
};

function isBlockingFlag(flag) {
  return flag !== 'SECONDARY_TRIAGE_UNAVAILABLE';
}

function priority(row) {
  if (row.triage_flags.some(isBlockingFlag)) return 2;
  return row.triage_flags.length || row.requires_blind_entry ? 1 : 0;
}

function needsBlindEntry(review, row) {
  return review.is_handwritten === true || row.requires_blind_entry || row.triage_flags.length > 0;
}

function jpegSource(crop) {
  return typeof crop === 'string' && crop.startsWith('/9j/') && crop.length % 4 === 0 && /^[A-Za-z0-9+/]+={0,2}$/.test(crop)
    ? `data:image/jpeg;base64,${crop}` : null;
}

function PrescriptionCrop({ src, status, name, onError, original = false }) {
  const dialog = useRef(null);
  const titleId = useId();
  if (status !== 'ready') return (
    <p className={`missing-crop${status === 'unavailable' ? ' evidence-unavailable' : ''}`} role="status">
      <FileText size={18} aria-hidden="true" />
      {status === 'loading' ? 'Checking prescription evidence…' : 'Prescription evidence unavailable. This row cannot be confirmed.'}
    </p>
  );

  const alt = original ? 'Original uploaded prescription' : `Prescription crop for ${name}`;
  return (
    <>
      <button className="crop-button" type="button" onClick={() => dialog.current.showModal()} aria-haspopup="dialog">
        <img className="medicine-crop" src={src} alt={alt} onError={onError} />
        <span><Maximize2 size={15} aria-hidden="true" /> {original ? 'Enlarge original' : 'Enlarge crop'}</span>
      </button>
      <dialog className="crop-dialog" ref={dialog} aria-labelledby={titleId}>
        <header className="crop-dialog-heading">
          <h2 id={titleId}>{alt}</h2>
          <form method="dialog"><button className="text-button" type="submit" aria-label="Close crop"><X size={20} aria-hidden="true" /></button></form>
        </header>
        <img className="medicine-crop" src={src} alt={alt} loading="lazy" onError={onError} />
      </dialog>
    </>
  );
}

export default function ReviewTriagePage({ review, countVerified, onApprove, onReject, loadReference, searchDataset }) {
  const [index, setIndex] = useState(0);
  const [catalogueDrafts, setCatalogueDrafts] = useState({});
  const [drafts, setDrafts] = useState(() => Object.fromEntries(review.medicines.map((row) => [row.row_number, makeDraft(row, needsBlindEntry(review, row))])));
  const [evidence, setEvidence] = useState({});
  const [error, setError] = useState('');
  const [pending, setPending] = useState('');
  const submitting = useRef(false);
  const heading = useRef(null);
  const errorAlert = useRef(null);
  const crops = useMemo(() => new Map(review.medicines.map((row) => [row.row_number, jpegSource(row.crop_base64)])), [review.medicines]);
  const rows = review.medicines.toSorted((left, right) => priority(right) - priority(left));
  const flagged = rows.filter((row) => row.triage_flags.length > 0).length;
  const row = rows[index];
  const name = row?.brand || row?.name || `Medicine line ${row?.row_number}`;
  const selectedId = row && drafts[row.row_number].catalog_id;
  const blind = row && needsBlindEntry(review, row);
  const adaption = row?.adaption_triage;
  const reviewFlags = review.review_flags ?? [];
  const original = jpegSource(review.review_image_base64);
  const checks = rows.map((item) => {
    const status = crops.get(item.row_number) ? (evidence[item.row_number] ?? 'loading') : 'unavailable';
    const blocked = item.triage_flags.some(isBlockingFlag) || status === 'unavailable';
    const check = checkDraft(drafts[item.row_number], item.row_number);
    const complete = !blocked && status === 'ready' && Boolean(check.payload);
    return { ...check, status, blocked, complete, label: blocked ? 'Blocked' : complete ? 'Confirmed' : 'Pending' };
  });
  const active = checks[index];
  const blocked = checks.filter((check) => check.blocked).length;
  const completed = checks.filter((check) => check.complete).length;
  const approvalBlocked = blocked > 0 || !row || reviewFlags.some(isBlockingFlag);
  const canApprove = countVerified && !approvalBlocked && completed === rows.length && !pending;

  const markUnavailable = useCallback((rowNumber) => {
    setEvidence((previous) => ({ ...previous, [rowNumber]: 'unavailable' }));
    setDrafts((previous) => previous[rowNumber].confirmed
      ? { ...previous, [rowNumber]: { ...previous[rowNumber], confirmed: false } } : previous);
  }, []);

  useEffect(() => {
    let activeReview = true;
    for (const [rowNumber, src] of crops) {
      if (!src) continue;
      const image = new Image();
      image.src = src;
      image.decode().then(() => {
        if (activeReview) setEvidence((previous) => previous[rowNumber] === 'unavailable'
          ? previous : { ...previous, [rowNumber]: 'ready' });
      }).catch(() => { if (activeReview) markUnavailable(rowNumber); });
    }
    return () => { activeReview = false; };
  }, [crops, markUnavailable]);

  useEffect(() => { heading.current?.focus(); }, [index]);
  useEffect(() => { if (error) errorAlert.current?.focus(); }, [error]);

  function changeCatalogue(draft) {
    setCatalogueDrafts((previous) => ({ ...previous, [row.row_number]: draft }));
    setDrafts((previous) => ({
      ...previous, [row.row_number]: { ...previous[row.row_number], catalog_id: draft.catalogId ?? '', confirmed: false },
    }));
  }

  async function approve() {
    if (!canApprove || submitting.current) return;
    submitting.current = true;
    setError('');
    setPending('approve');
    try {
      await onApprove(checks.map((check) => check.payload));
    } catch (failure) {
      const affected = Number.isSafeInteger(failure?.row_number)
        ? rows.findIndex((item) => item.row_number === failure.row_number) : -1;
      if (affected >= 0) {
        setIndex(affected);
        setError(`The server rejected source row ${rows[affected].row_number}. Review it against the prescription and retry.`);
      } else {
        const message = Number.isInteger(failure?.status) ? APPROVAL_ERRORS[failure.status] : undefined;
        setError(message ?? 'Approval could not be confirmed. Your entries are still here.');
      }
    } finally {
      submitting.current = false;
      setPending('');
    }
  }

  async function reject() {
    if (submitting.current) return;
    submitting.current = true;
    setError('');
    setPending('reject');
    try {
      await onReject();
    } catch {
      setError('Rejection could not be confirmed. Your entries are still here.');
    } finally {
      submitting.current = false;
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
      {row && <div className="review-toolbar">
        <section className="verification-summary" aria-labelledby="verification-title">
          <h2 id="verification-title">Review progress</h2>
          <p role="status">{completed} of {rows.length} rows confirmed locally{blocked > 0 && ` · ${blocked} blocked`}</p>
          <progress aria-labelledby="verification-title" max={rows.length} value={completed} />
        </section>
        {rows.length > 1 && (
          <nav className="medicine-navigation" aria-label="Medicine navigation">
            <button className="secondary-button" type="button" disabled={!!pending || index === 0} onClick={() => setIndex(index - 1)}>
              <ArrowLeft size={16} aria-hidden="true" /> Previous
            </button>
            <button className="secondary-button" type="button" disabled={!!pending || index === rows.length - 1} onClick={() => setIndex(index + 1)}>
              Next <ArrowRight size={16} aria-hidden="true" />
            </button>
          </nav>
        )}
      </div>}
      {reviewFlags.length > 0 && (
        <ul className="flags" aria-label="Prescription flags">
          {reviewFlags.map((flag) => <li key={flag} className="flag-block">{FLAG_LABELS[flag] ?? flag}</li>)}
        </ul>
      )}
      {approvalBlocked && (
        <p className="review-blocker" role="alert">
          <ShieldAlert size={19} aria-hidden="true" />
          <span><strong>Approval blocked.</strong> Review the flagged or unavailable evidence. Unresolved conflicts or unsupported medicines require clarification from the pharmacist or prescriber.</span>
        </p>
      )}
      {error && <p className="review-blocker" ref={errorAlert} tabIndex={-1} role="alert">
        <TriangleAlert size={19} aria-hidden="true" /> {error}
      </p>}
      {original && <div className="original-evidence">
        <h2>Original uploaded prescription</h2>
        <PrescriptionCrop src={original} status="ready" original />
      </div>}
      {row && <div className="review-workspace" inert={Boolean(pending)}>
        <nav className="medicine-queue" aria-label="Medicine queue">
          <h2>Medicine queue</h2>
          <ol>
            {rows.map((item, position) => (
              <li key={item.row_number}>
                <button type="button" aria-current={position === index ? 'step' : undefined} onClick={() => setIndex(position)}>
                  <span className="queue-meta">Row {item.row_number}
                    <span className="row-status" data-state={checks[position].label}>{checks[position].label}</span>
                  </span>
                  <strong>{item.brand || item.name || `Medicine line ${item.row_number}`}</strong>
                </button>
              </li>
            ))}
          </ol>
        </nav>
        <article className="evidence-row" key={row.row_number} aria-labelledby="medicine-title">
          <header className="medicine-heading">
            <h2 id="medicine-title">{name}</h2>
            <span className="queue-meta">Source row {row.row_number}
              <span className="row-status" data-state={active.label}>{active.label}</span>
            </span>
          </header>
          <div className="evidence-crop">
            <h3>Original prescription crop</h3>
            <PrescriptionCrop src={crops.get(row.row_number)} status={active.status} name={name}
              onError={() => markUnavailable(row.row_number)} />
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
            {blind && (!onApprove || active.blocked) && (
              <p className="blind-entry"><ShieldAlert size={17} aria-hidden="true" /> Independent entry required</p>
            )}
            <DrugAutocomplete catalogId={row.catalog_id} writtenName={row.brand || row.name}
              draft={catalogueDrafts[row.row_number]} onDraftChange={changeCatalogue} />
            {onApprove && !active.blocked && <ApprovalFields draft={drafts[row.row_number]} check={active}
              blind={blind} onChange={(value) => setDrafts((previous) => ({ ...previous, [row.row_number]: value }))} />}
            {loadReference && selectedId && <MedicineReference key={selectedId} catalogId={selectedId}
              loadReference={loadReference} showDosing={!blind || active.blocked || active.complete} />}
            {searchDataset && !selectedId && <MedicineDatasetSearch
              writtenName={row.brand || row.name} searchDataset={searchDataset} />}
          </div>
        </article>
      </div>}
      {onApprove && <div className="approval-footer" aria-busy={Boolean(pending)}>
        <p id="approval-readiness" role="status">{approvalBlocked ? 'Approval blocked by the prescription review.'
          : !countVerified ? 'Verify the medicine count before approval.'
          : completed < rows.length ? 'Confirm every row before submitting.' : 'All rows confirmed. The server verifies the review on submission.'}</p>
        <button className="primary-button" type="button" onClick={approve} disabled={!canApprove} aria-describedby="approval-readiness">
          {pending === 'approve' ? 'Signing…' : 'Approve and sign'}
        </button>
        {onReject && <button className="secondary-button" type="button" onClick={reject} disabled={!!pending}>
          {pending === 'reject' ? 'Rejecting…' : 'Reject prescription'}
        </button>}
      </div>}
    </section>
  );
}
