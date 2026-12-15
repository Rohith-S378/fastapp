import React from 'react';
import { getSlots, slotNames, slots } from '../reviewDraft.js';

export default function ApprovalFields({ draft, check, onChange, blind }) {
  const { choices, fixed, needed } = getSlots(draft);
  const selected = Object.keys(choices);
  const set = (field, value) => onChange({ ...draft, [field]: value, confirmed: field === 'confirmed' ? value : false });
  function setAnchor(slot, field, value) {
    set('anchors', { ...draft.anchors, [slot]: { ...draft.anchors[slot], [field]: value } });
  }

  return (
    <div className="approval-fields">
      <fieldset className="approval-group"><legend>Dosing</legend>
        {blind && <p className="field-feedback">Enter the dosing details from the original prescription crop.</p>}
        <div className="approval-grid">
          <label><span className="field-label">Frequency</span><input value={draft.frequency} placeholder="1-0-1, BD, or HS"
            onChange={(event) => set('frequency', event.target.value)} maxLength={64} /></label>
          <label><span className="field-label">Duration (days)</span><input type="number" min="1" value={draft.duration_days}
            onChange={(event) => set('duration_days', event.target.value)} /></label>
          <label className="approval-wide"><span className="field-label">Food rule</span><select value={draft.food_rule} onChange={(event) => set('food_rule', event.target.value)}>
            <option value="">Select</option><option value="before_food">Before food</option><option value="after_food">After food</option><option value="anytime">Anytime</option>
          </select></label>
        </div>
      </fieldset>
      <fieldset className="approval-group"><legend>Schedule</legend>
        {!fixed && <fieldset className="approval-slots"><legend>Choose {needed} time slots</legend>
          {slots.map((slot) => <label className="review-check" key={slot}><input type="checkbox" checked={draft.anchors[slot].selected}
            onChange={(event) => setAnchor(slot, 'selected', event.target.checked)} />{slotNames[slot]}</label>)}
        </fieldset>}
        {selected.map((slot) => <fieldset className="approval-anchor" key={slot}><legend>{slotNames[slot]} anchor</legend>
          <div className="approval-grid">
            <label><span className="field-label">Time</span><input type="time" value={draft.anchors[slot].scheduled_time}
              onChange={(event) => setAnchor(slot, 'scheduled_time', event.target.value)} /></label>
            <label><span className="field-label">Grace (minutes)</span><input type="number" min="0" max="1440" value={draft.anchors[slot].grace_minutes}
              onChange={(event) => setAnchor(slot, 'grace_minutes', event.target.value)} /></label>
            {!!needed && <label><span className="field-label">Pills in this slot</span><input type="number" min="1" max="2" value={draft.anchors[slot].quantity}
              onChange={(event) => setAnchor(slot, 'quantity', event.target.value)} /></label>}
          </div>
        </fieldset>)}
        <label className="review-check"><input type="checkbox" checked={draft.high_risk}
          onChange={(event) => set('high_risk', event.target.checked)} />High-risk reminder</label>
      </fieldset>
      <fieldset className="approval-group"><legend>Dispensing</legend>
        <label><span className="field-label">Dispensed quantity</span><input type="number" min="0" value={draft.dispensed_quantity}
          onChange={(event) => set('dispensed_quantity', event.target.value)} /></label>
        {check.required !== null && <p className={check.shortage ? 'inline-error' : 'field-feedback'} role="status">
          {check.shortage ? 'Shortage. ' : ''}{check.required} pills required.
          {check.surplus && ' The surplus will be recorded if approval succeeds.'}
        </p>}
      </fieldset>
      <label className="review-check"><input type="checkbox" checked={draft.confirmed}
        disabled={!check.canConfirm || check.status !== 'ready'} onChange={(event) => set('confirmed', event.target.checked)} />
        I checked this row against the prescription
      </label>
    </div>
  );
}
