import React, { useState } from 'react';
import { FileText, TriangleAlert } from 'lucide-react';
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

export default function ReviewTriagePage({ review }) {
  const rows = review.medicines.map((row, index) => ({ ...row, sourceNumber: row.row_number ?? index + 1 }));
  const sorted = rows.toSorted((left, right) => priority(right) - priority(left));
  const flagged = rows.filter((row) => row.triage_flags.length > 0).length;

  return (
    <section className="review-layout" aria-labelledby="review-title">
      <header className="page-heading review-heading">
        <div>
          <h1 id="review-title" tabIndex={-1}>Prescription review</h1>
          <p className="prescription-id">{review.rx_id}</p>
        </div>
        <div className="review-counts">
          <span><FileText size={17} aria-hidden="true" /> {rows.length} {rows.length === 1 ? 'medicine' : 'medicines'}</span>
          <span className={flagged ? 'count-flagged' : undefined}><TriangleAlert size={17} aria-hidden="true" /> {flagged} flagged</span>
        </div>
      </header>
      {flagged > 0 && (
        <p className="review-alert"><TriangleAlert size={19} aria-hidden="true" /> Review flagged medicines first. Check each flag against the prescription crop.</p>
      )}
      {sorted.length === 0 && <p className="missing-crop review-empty">No medicine rows were returned for this prescription.</p>}
      {sorted.length > 0 && (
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
                  <DrugAutocomplete catalogId={row.catalog_id} />
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
