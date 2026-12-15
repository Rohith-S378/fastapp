import React, { useEffect, useRef, useState } from 'react';
import { BookOpen } from 'lucide-react';

const SCOPES = {
  product: 'Product label',
  ingredient: 'Ingredient reference',
  check_formulation: 'Formulation needs verification',
};

export default function MedicineReference({ catalogId, loadReference, showDosing }) {
  const [reference, setReference] = useState(null);
  const [status, setStatus] = useState('idle');
  const request = useRef(null);

  useEffect(() => () => request.current?.abort(), []);

  async function openReference() {
    const controller = new AbortController();
    request.current = controller;
    setStatus('loading');
    try {
      const data = await loadReference(catalogId, { signal: controller.signal });
      if (controller.signal.aborted) return;
      if (data?.catalog_id !== catalogId) throw new Error('Reference does not match the selected medicine');
      setReference(data);
      setStatus('ready');
    } catch {
      if (!controller.signal.aborted) setStatus('error');
    }
  }

  if (!reference) {
    return (
      <div className="medicine-reference">
        <button className="secondary-button" type="button" onClick={openReference} disabled={status === 'loading'}>
          <BookOpen size={16} aria-hidden="true" />
          {status === 'loading' ? 'Loading medicine reference…' : status === 'error' ? 'Retry medicine reference' : 'Open medicine reference'}
        </button>
        {status === 'error' && <p className="field-feedback" role="status">Medicine reference is unavailable.</p>}
      </div>
    );
  }

  const summary = reference.summary ?? reference.source_summary;
  return (
    <section className="medicine-reference" aria-label="Medicine reference" aria-live="polite">
      <h3>Medicine reference</h3>
      <p className="field-feedback">{SCOPES[reference.scope]}</p>
      {reference.note && <p role="status">{reference.note}</p>}
      {summary && <dl>
        <div><dt>Uses</dt><dd>{summary.uses}</dd></div>
        {summary.precautions && <div><dt>Precautions and interactions</dt><dd>{summary.precautions}</dd></div>}
        {summary.side_effects && <div><dt>Side effects</dt><dd>{summary.side_effects}</dd></div>}
      </dl>}
      {summary && <p className="field-feedback">
        {reference.summary ? 'Gemini summary.' : 'Source summary.'} Check the source for full details.
      </p>}
      {!summary && !reference.note && <p>Summary unavailable. Open the reference source for uses and safety information.</p>}
      <dl>
        <div>
          <dt>Label dosing for reference</dt>
          <dd>
            {reference.label_dosing
              ? showDosing
                ? reference.label_dosing
                : 'Confirm the blind entry against the prescription to display reference dosing.'
              : 'No verified dose shown for this formulation. Check the current product label and prescription.'}
          </dd>
        </div>
      </dl>
      <ul aria-label="Reference sources">
        {Object.entries(reference.sources).map(([name, url]) => (
          <li key={url}><a href={url} target="_blank" rel="noreferrer">{name}</a></li>
        ))}
      </ul>
    </section>
  );
}
