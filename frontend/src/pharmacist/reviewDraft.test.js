import assert from 'node:assert/strict';
import test from 'node:test';
import { checkDraft, makeDraft } from './reviewDraft.js';

const row = {
  catalog_id: 'drug_01', raw_pattern: '1-0-1', food_rule: 'after food', duration_days: 5,
};

test('a blind draft keeps extracted dosing out of the review fields', () => {
  const draft = makeDraft(row, true);
  assert.deepEqual([draft.frequency, draft.food_rule, draft.duration_days], ['', '', '']);
});

test('confirmation requires a complete row without a shortage', () => {
  const draft = makeDraft(row);
  const shortage = checkDraft({ ...draft, dispensed_quantity: '9', confirmed: true }, 7);
  assert.equal(shortage.required, 10);
  assert.equal(shortage.shortage, true);
  assert.equal(shortage.canConfirm, false);
  assert.equal(shortage.payload, null);

  const surplus = checkDraft({ ...draft, dispensed_quantity: '11' }, 7);
  assert.equal(surplus.surplus, true);
  assert.equal(surplus.canConfirm, true);
  assert.equal(surplus.payload, null);
  assert.equal(checkDraft({ ...draft, dispensed_quantity: '11', confirmed: true }, 7).payload.row_number, 7);
});
