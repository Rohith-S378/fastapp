import React, { useState } from 'react';
import { FileText, TriangleAlert } from 'lucide-react';
import DrugAutocomplete from '../components/DrugAutocomplete.jsx';
import ApprovalFields from '../components/ApprovalFields.jsx';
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
};

function priority(row) {
  if (row.triage_flags.some((flag) => flag === 'CONFLICT_DETECTED' || flag.startsWith('OUT_OF_SCOPE_'))) return 2;
  return row.triage_flags.length || row.requires_blind_entry ? 1 : 0;
}

function PrescriptionCrop({ crop, name }) {
  const [failed, setFailed] = useState(false);
  const valid = typeof crop === 'string' && /^[A-Za-z0-9+/]+={0,2}$/.test(crop);
  return valid && !failed
    ? <img className="medicine-crop" src={`data:image/jpeg;base64,${crop}`} alt={`Prescription crop for ${name}`}
        onError={() => setFailed(true)} />
    : <p className="missing-crop"><FileText size={18} aria-hidden="true" /> Crop unavailable</p>;
}

export default function ReviewTriagePage({ review, onApprove }) {
  const rows = review.medicines.map((row, index) => ({ ...row, sourceNumber: row.row_number ?? index + 1 }));
  const sorted = rows.toSorted((left, right) => priority(right) - priority(left));
  const flagged = rows.filter((row) => row.triage_flags.length > 0).length;
  const [count, setCount] = useState('');
  const [unlocked, setUnlocked] = useState(false);
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const [drafts, setDrafts] = useState(() => Object.fromEntries(rows.map((row) => [row.sourceNumber, makeDraft(row)])));
  const blocked = rows.some((row) => row.triage_flags.some((flag) => flag !== 'SECONDARY_TRIAGE_UNAVAILABLE') || !row.crop_base64);
  const checks = Object.fromEntries(rows.map((row) => [row.sourceNumber, checkDraft(drafts[row.sourceNumber], row.sourceNumber)]));
  const payload = rows.map((row) => checks[row.sourceNumber].payload);

  async function approve(event) {
    event.preventDefault();
    if (blocked || pending || payload.some((row) => !row)) return;
    setError('');
    setPending(true);
    try { await onApprove({ medicine_count: Number(count), medicines: payload }); }
    catch (failure) { setError(failure.status ? failure.message : 'Could not sign or verify the prescription. Check the server and try again.'); }
    finally { setPending(false); }
  }

  return (
    <section className="review-layout" aria-labelledby="review-title">
      <header className="page-heading review-heading">
        <div>
          <h1 id="review-title" tabIndex={-1}>Prescription review</h1>
          <p className="prescription-id">{review.rx_id}</p>
        </div>
        {(!onApprove || unlocked) && <div className="review-counts">
          <span><FileText size={17} aria-hidden="true" /> {rows.length} {rows.length === 1 ? 'medicine' : 'medicines'}</span>
          <span className={flagged ? 'count-flagged' : undefined}><TriangleAlert size={17} aria-hidden="true" /> {flagged} flagged</span>
        </div>}
      </header>
      {onApprove && !unlocked && <form className="approval-gate" onSubmit={(event) => {
        event.preventDefault();
        if (Number(count) === rows.length && rows.length > 0) { setUnlocked(true); setError(''); }
        else setError('The count does not match. Recount the medicines on the original prescription.');
      }}>
        <label className="field-label" htmlFor="medicine-count">Medicine count on the original prescription</label>
        <input id="medicine-count" type="number" min="1" value={count} required onChange={(event) => setCount(event.target.value)} />
        {error && <p className="inline-error" role="alert">{error}</p>}
        <button className="primary-button" type="submit">Unlock review</button>
      </form>}
      {(!onApprove || unlocked) && flagged > 0 && (
        <p className="review-alert"><TriangleAlert size={19} aria-hidden="true" /> Review flagged medicines first. Check each flag against the prescription crop.</p>
      )}
      {(!onApprove || unlocked) && sorted.length === 0 && <p className="missing-crop review-empty">No medicine rows were returned for this prescription.</p>}
      {(!onApprove || unlocked) && sorted.length > 0 && (
        <form onSubmit={approve}>
        <div className="evidence-list">
          <div className="evidence-columns" aria-hidden="true">
            <span>Prescription evidence</span>
            <span>Safety and catalogue</span>
          </div>
          {sorted.map((row) => {
            const name = row.brand || row.name || `Medicine ${row.sourceNumber}`;
            return (
              <article className="evidence-row" key={row.sourceNumber} aria-label={name}>
                <div>
                  <header className="medicine-heading">
                    <h2>{name}</h2>
                    <span>Source row {row.sourceNumber}</span>
                  </header>
                  <PrescriptionCrop crop={row.crop_base64} name={name} />
                </div>
                <div className="evidence-review">
                  {row.triage_flags.length > 0 && (
                    <ul className="flags" aria-label="Safety flags">
                      {row.triage_flags.map((flag) => (
                        <li key={flag} className={flag === 'CONFLICT_DETECTED' || flag.startsWith('OUT_OF_SCOPE_') ? 'flag-block' : 'flag-review'}>
                          <TriangleAlert size={15} aria-hidden="true" /> <span>{FLAG_LABELS[flag] ?? flag}<code>{flag}</code></span>
                        </li>
                      ))}
                    </ul>
                  )}
                  <DrugAutocomplete catalogId={row.catalog_id} onSelect={(drug) => setDrafts((current) => ({
                    ...current, [row.sourceNumber]: { ...current[row.sourceNumber], catalog_id: drug?.id ?? '', confirmed: false },
                  }))} />
                  {onApprove && !blocked && <ApprovalFields draft={drafts[row.sourceNumber]} check={checks[row.sourceNumber]}
                    blind={row.requires_blind_entry} onChange={(value) => setDrafts((current) => ({ ...current, [row.sourceNumber]: value }))} />}
                </div>
              </article>
            );
          })}
        </div>
        {onApprove && <div className="approval-footer">
          {blocked && <p role="alert" className="inline-error">Resolve the safety flags or missing evidence before signing a new review.</p>}
          {error && <p role="alert" className="inline-error">{error}</p>}
          <button className="primary-button" type="submit" disabled={blocked || pending || payload.some((row) => !row)}>
            {pending ? 'Signing…' : 'Approve and sign'}
          </button>
        </div>}
        </form>
      )}
    </section>
  );
}
