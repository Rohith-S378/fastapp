import React, { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, Check, FileText, Maximize2, ShieldAlert, TriangleAlert, X } from 'lucide-react';
import DrugAutocomplete from '../components/DrugAutocomplete.jsx';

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

function isBlockingFlag(flag) {
  return flag === 'CONFLICT_DETECTED' || flag.startsWith('OUT_OF_SCOPE_');
}

function priority(row) {
  if (row.triage_flags.some(isBlockingFlag)) return 2;
  return row.triage_flags.length || row.requires_blind_entry ? 1 : 0;
}

function PrescriptionCrop({ crop, name }) {
  const [failed, setFailed] = useState(false);
  const dialog = useRef(null);
  const valid = typeof crop === 'string' && /^[A-Za-z0-9+/]+={0,2}$/.test(crop);
  if (!valid || failed) return <p className="missing-crop"><FileText size={18} aria-hidden="true" /> Crop unavailable</p>;

  const src = `data:image/jpeg;base64,${crop}`;
  const alt = `Prescription crop for ${name}`;
  return (
    <>
      <button className="crop-button" type="button" onClick={() => dialog.current.showModal()} aria-haspopup="dialog">
        <img className="medicine-crop" src={src} alt={alt} onError={() => setFailed(true)} />
        <span><Maximize2 size={15} aria-hidden="true" /> Enlarge crop</span>
      </button>
      <dialog className="crop-dialog" ref={dialog} aria-labelledby="crop-title">
        <header className="crop-dialog-heading">
          <h2 id="crop-title">Original prescription crop</h2>
          <form method="dialog"><button className="text-button" type="submit" aria-label="Close crop"><X size={20} aria-hidden="true" /></button></form>
        </header>
        <img className="medicine-crop" src={src} alt={alt} loading="lazy" />
      </dialog>
    </>
  );
}

export default function ReviewTriagePage({ review }) {
  const [index, setIndex] = useState(0);
  const [drafts, setDrafts] = useState({});
  const heading = useRef(null);
  const rows = review.medicines.toSorted((left, right) => priority(right) - priority(left));
  const flagged = rows.filter((row) => row.triage_flags.length > 0).length;
  const row = rows[index];
  const name = row.brand || row.name || `Medicine line ${row.row_number}`;

  useEffect(() => { heading.current?.focus(); }, [index]);

  return (
    <section className="review-layout" aria-labelledby="review-title">
      <header className="page-heading review-heading">
        <div>
          <p className="prescription-id">{review.rx_id}</p>
          <h1 id="review-title" ref={heading} tabIndex={-1}>Medicine {index + 1} of {rows.length}</h1>
        </div>
        <div className="review-counts">
          <span className="count-verified"><Check size={16} aria-hidden="true" /> Count verified</span>
          {flagged > 0 && <span className="count-flagged"><TriangleAlert size={16} aria-hidden="true" /> {flagged} flagged</span>}
        </div>
      </header>
      <div className="review-workspace">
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
            {row.requires_blind_entry && (
              <p className="blind-entry"><ShieldAlert size={17} aria-hidden="true" /> Independent entry required</p>
            )}
            <DrugAutocomplete catalogId={row.catalog_id} draft={drafts[row.row_number]}
              onDraftChange={(draft) => setDrafts((previous) => ({ ...previous, [row.row_number]: draft }))} />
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
      </div>
    </section>
  );
}
