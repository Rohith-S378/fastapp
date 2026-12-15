export const slots = ['morning', 'afternoon', 'night', 'bedtime'];
export const slotNames = { morning: 'Morning', afternoon: 'Afternoon', night: 'Night', bedtime: 'Bedtime' };
const initialTimes = { morning: '08:00', afternoon: '13:00', night: '20:00', bedtime: '22:00' };
const frequencies = { OD: 1, BD: 2, TDS: 3, HS: 1 };
const foodRules = { ac: 'before_food', 'before food': 'before_food', pc: 'after_food', 'after food': 'after_food', anytime: 'anytime', 'with or without food': 'anytime' };

export function makeDraft(row, blind = row.requires_blind_entry) {
  let frequency = '';
  if (!blind) {
    frequency = row.raw_frequency?.trim().toUpperCase() === 'HS' ? 'HS' : row.raw_pattern || row.raw_frequency || '';
  }
  return {
    catalog_id: row.catalog_id ?? '', frequency,
    food_rule: blind ? '' : (foodRules[row.food_rule?.trim().toLowerCase()] ?? ''),
    duration_days: blind ? '' : (row.duration_days ?? ''), dispensed_quantity: '',
    high_risk: false, confirmed: false,
    anchors: Object.fromEntries(slots.map((slot) => [slot, { selected: false, scheduled_time: initialTimes[slot], grace_minutes: 120, quantity: '' }])),
  };
}

export function getSlots(draft) {
  const frequency = draft.frequency.trim().toUpperCase().replace(/[–—−]/g, '-').replace(/\s+/g, '');
  if (/^[012]-[012]-[012]$/.test(frequency)) {
    return { fixed: true, choices: Object.fromEntries(frequency.split('-').flatMap((count, index) =>
      count === '0' ? [] : [[slots[index], Number(count)]])) };
  }
  if (!Object.hasOwn(frequencies, frequency)) return { fixed: true, choices: {} };
  const selected = frequency === 'HS' ? ['bedtime'] : slots.filter((slot) => draft.anchors[slot].selected);
  return { fixed: frequency === 'HS', choices: Object.fromEntries(selected.map((slot) => [slot, Number(draft.anchors[slot].quantity)])),
    needed: frequencies[frequency] };
}

export function checkDraft(draft, rowNumber) {
  const { choices, needed } = getSlots(draft);
  const names = Object.keys(choices);
  const duration = Number(draft.duration_days);
  const dispensed = Number(draft.dispensed_quantity);
  const anchors = Object.fromEntries(names.map((slot) => {
    const anchor = draft.anchors[slot];
    return [slot, { scheduled_time: anchor.scheduled_time, grace_minutes: Number(anchor.grace_minutes), quantity: choices[slot] }];
  }));
  const scheduleValid = names.length > 0 && (!needed || names.length === needed) && names.every((name, index) => {
    const anchor = anchors[name];
    return [1, 2].includes(anchor.quantity) && /^([01]\d|2[0-3]):[0-5]\d$/.test(anchor.scheduled_time) &&
      (index === 0 || anchor.scheduled_time > anchors[names[index - 1]].scheduled_time) &&
      draft.anchors[name].grace_minutes !== '' && Number.isInteger(anchor.grace_minutes) && anchor.grace_minutes >= 0 && anchor.grace_minutes <= 1440;
  });
  const required = scheduleValid && Number.isSafeInteger(duration) && duration > 0 ?
    Object.values(choices).reduce((total, count) => total + count, 0) * duration : null;
  const entered = draft.dispensed_quantity !== '' && Number.isSafeInteger(dispensed) && dispensed >= 0;
  const shortage = required !== null && entered && dispensed < required;
  const surplus = required !== null && entered && dispensed > required;
  const canConfirm = Boolean(scheduleValid && required !== null && entered && !shortage && draft.catalog_id && draft.food_rule);
  const payload = canConfirm && draft.confirmed ? {
    row_number: rowNumber, catalog_id: draft.catalog_id, frequency: draft.frequency.trim(), food_rule: draft.food_rule,
    duration_days: duration, dispensed_quantity: dispensed, high_risk: draft.high_risk, confirmed: true, slot_anchors: anchors,
  } : null;
  return { payload, required, shortage, surplus, canConfirm };
}
