export const DAY = 86_400_000;
const MINUTE = 60_000;
const IST = 330 * MINUTE;
export const UNDO_MS = 10_000;
const slots = ['morning', 'afternoon', 'night', 'bedtime'];
const identities = ['blue_circle', 'orange_triangle', 'green_square', 'purple_diamond', 'red_star'];
const foods = { before_food: 'food_before', after_food: 'food_after', anytime: 'food_anytime' };

export function dayStart(at) {
  return Math.floor((at + IST) / DAY) * DAY - IST;
}

export function dayProgress(at) {
  return (at - dayStart(at)) / DAY;
}

export function compilePlan(plan, demoStart) {
  const issued = Date.parse(plan?.issued_at);
  if (!plan?.plan_id || !Number.isFinite(issued) || (plan.time_zone && plan.time_zone !== 'Asia/Kolkata')) {
    throw new Error('Unsupported plan date or time zone');
  }
  if (plan.status === 'stopped' || plan.status === 'rejected') return [];
  if (!Array.isArray(plan.medicines) || !plan.medicines.length) throw new Error('Empty medication plan');
  if (new Set(plan.medicines.map((med) => med.med_id)).size !== plan.medicines.length ||
      new Set(plan.medicines.map((med) => med.identity_id)).size !== plan.medicines.length) throw new Error('Duplicate medicine');

  const rules = plan.medicines.flatMap((med) => {
    if (!med.med_id || !identities.includes(med.identity_id) || !['tablet', 'capsule'].includes(med.form) ||
        !Number.isSafeInteger(med.duration_days) || med.duration_days < 1 || !Array.isArray(med.slots) || !med.slots.length) {
      throw new Error('Unsupported medicine');
    }
    const ordered = med.slots.map((slot) => {
      if (!slots.includes(slot.time_slot) || !/^([01]\d|2[0-3]):[0-5]\d$/.test(slot.scheduled_time) ||
          !Number.isSafeInteger(slot.grace_minutes) || slot.grace_minutes < 0 ||
          ![1, 2].includes(slot.quantity) || !Object.hasOwn(foods, slot.food_rule)) throw new Error('Unsupported dose slot');
      const [hour, minute] = slot.scheduled_time.split(':').map(Number);
      return { ...slot, offset: (hour * 60 + minute) * MINUTE };
    }).sort((a, b) => a.offset - b.offset);
    if (new Set(ordered.map((slot) => slot.time_slot)).size !== ordered.length ||
        new Set(ordered.map((slot) => slot.offset)).size !== ordered.length) throw new Error('Duplicate dose slot');
    let start = dayStart(issued);
    if (start + ordered.at(-1).offset < issued) start += DAY;
    return ordered.map((slot, index) => {
      const first = start + slot.offset;
      const nextOffset = ordered[index + 1]?.offset ?? DAY + ordered[0].offset;
      const quantity = `qty_${slot.quantity}_${med.form}${slot.quantity === 2 ? 's' : ''}`;
      return {
        medId: med.med_id, identity: med.identity_id, form: med.form, highRisk: med.high_risk === true,
        slot: slot.time_slot, quantity: slot.quantity, food: slot.food_rule, first: first < issued ? first + DAY : first,
        last: first + (med.duration_days - 1) * DAY,
        window: Math.min(nextOffset - slot.offset, Math.max(1, slot.grace_minutes) * MINUTE),
        clips: [`slot_${slot.time_slot}`, `id_${med.identity_id}`, quantity, foods[slot.food_rule]],
      };
    }).filter((rule) => rule.first <= rule.last && Number.isFinite(rule.last));
  });

  const shift = Number.isFinite(demoStart) && rules.length ? demoStart - Math.min(...rules.map((rule) => rule.first)) : 0;
  return rules.map((rule) => ({ ...rule, first: rule.first + shift, last: rule.last + shift }));
}

function occurrence(rule, at, now, log) {
  const id = JSON.stringify([rule.medId, rule.slot, at]);
  const expiresAt = at + rule.window;
  const recorded = log[id];
  const state = recorded?.action === 'taken' ? 'taken' : recorded?.action === 'missed' ? 'missed' :
    now < at ? 'scheduled' : now < expiresAt ? 'due' : 'expired';
  return { ...rule, id, at, expiresAt, repeatAt: at + Math.max(MINUTE, rule.window / 2), state, recorded };
}

export function readSchedule(rules, now, log = {}) {
  const cutoff = dayStart(now) - 6 * DAY;
  const doses = rules.flatMap((rule) => {
    const first = Math.max(rule.first, rule.first + Math.ceil((cutoff - rule.first) / DAY) * DAY);
    const last = Math.min(rule.last, Math.max(first, now + DAY));
    const entries = [];
    for (let at = first; at <= last; at += DAY) entries.push(occurrence(rule, at, now, log));
    return entries;
  }).sort((a, b) => a.at - b.at || a.medId.localeCompare(b.medId));
  const due = doses.filter((dose) => dose.state === 'due');
  const next = doses.find((dose) => dose.state === 'scheduled');
  const expired = doses.findLast((dose) => dose.state === 'expired' && now - dose.expiresAt < DAY);
  return { doses, due, next, expired };
}

export function canUndo(record, wallNow) {
  return record?.action === 'taken' && wallNow >= record.wallAt && wallNow < record.wallAt + UNDO_MS;
}
