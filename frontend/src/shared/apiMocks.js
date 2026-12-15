import conflict from '../../../shared/mocks/mock_conflict_gate_response.json';
import { claimDemo, demoCredentials } from '../pharmacist/demoClaim.js';
import approved from './fixtures/signed-plan.json';
import firstCrop from './fixtures/clean-crop-1.jpg?inline';
import secondCrop from './fixtures/clean-crop-2.jpg?inline';
import card from './fixtures/card.pdf?url';
import stickers from './fixtures/stickers.pdf?url';
import { ApiError } from './apiRequest.js';

const cleanId = 'rx_upload_clean_001';
const token = demoCredentials.claim_token;
const cleanRows = [
  { row_number: 1, brand: 'Dolo 650', catalog_id: 'drug_01', crop_base64: firstCrop.split(',')[1] },
  { row_number: 2, brand: 'Pan-D', catalog_id: 'drug_09', crop_base64: secondCrop.split(',')[1] },
];
const demoStatusKey = 'maatra-mock-approved';
let memoryApproval = false;
const rejected = new Set();
function isApproved() {
  try { return localStorage.getItem(demoStatusKey) === 'true'; }
  catch { return memoryApproval; }
}
function setApproved(value) {
  memoryApproval = value;
  try { localStorage.setItem(demoStatusKey, String(value)); } catch { /* The current tab still works. */ }
}
function isRejected(rxId) {
  try { return localStorage.getItem(`maatra-mock-rejected-${rxId}`) === 'true'; }
  catch { return rejected.has(rxId); }
}
function setRejected(rxId, value) {
  if (value) rejected.add(rxId);
  else rejected.delete(rxId);
  try { localStorage.setItem(`maatra-mock-rejected-${rxId}`, String(value)); } catch { /* Keep in-memory status. */ }
}

export const mockSigningPublicKey = approved.public_key;
export const mockApprovedPlan = Object.freeze({ raw_payload: approved.raw_payload, signature: approved.signature });

async function download(rxId, path, signal) {
  if (rxId !== cleanId || !isApproved()) throw new ApiError(404, 'No approved demo prescription was found');
  const response = await fetch(path, { signal });
  if (!response.ok) throw new ApiError(response.status, 'The demo PDF could not be loaded');
  return new Blob([await response.arrayBuffer()], { type: 'application/pdf' });
}

export const mockApi = {
  async uploadPrescription(file, consent) {
    if (consent !== true) throw new ApiError(400, 'Explicit consent is required');
    const isConflict = file?.name === 'rx_conflict_refusal.jpg';
    if (!isConflict && file?.name !== 'rx_clean_pass.jpg') throw new ApiError(422, 'Choose one of the two demo prescription images');
    if (!isConflict) setApproved(false);
    const rx_id = isConflict ? conflict.upload_id : cleanId;
    setRejected(rx_id, false);
    return { rx_id, upload_id: rx_id, claim_token: token, status: isConflict ? conflict.status : 'success',
      extracted_medicines: [], safety_warnings: isConflict ? conflict.safety_warnings : [], requires_pharmacist_review: true };
  },
  async getPrescriptionStatus(rxId) {
    if (![cleanId, conflict.upload_id].includes(rxId)) throw new ApiError(404, 'Unknown demo prescription');
    if (isRejected(rxId)) return { status: 'rejected' };
    return rxId === cleanId && isApproved() ? { status: 'approved', ...mockApprovedPlan } : { status: 'pending_review' };
  },
  async claimPrescription(credentials) {
    if (credentials.claim_token !== token) throw new ApiError(404, 'Unknown demo claim');
    if (isRejected(credentials.rx_id)) throw new ApiError(409, 'The demo prescription was rejected');
    if (credentials.rx_id === conflict.upload_id) return claimDemo(credentials);
    if (credentials.rx_id !== cleanId) throw new ApiError(404, 'Unknown demo claim');
    return { rx_id: cleanId, medicines: cleanRows.map((row) => ({ ...row, triage_flags: [], requires_blind_entry: true })) };
  },
  async approvePrescription({ rx_id, claim_token, medicine_count, medicines, action = 'approved' }) {
    if (claim_token !== token || ![cleanId, conflict.upload_id].includes(rx_id)) throw new ApiError(404, 'Unknown demo claim');
    if (isRejected(rx_id)) throw new ApiError(409, 'The demo prescription was rejected');
    if (action === 'rejected') {
      if (rx_id === cleanId && isApproved()) throw new ApiError(409, 'The demo prescription has already been approved');
      setRejected(rx_id, true);
      return { status: 'rejected' };
    }
    if (rx_id === conflict.upload_id) throw new ApiError(422, 'The conflict example cannot be approved');
    if (medicine_count !== 2 || medicines?.length !== 2 || medicines.some((row) => !row.confirmed)) {
      throw new ApiError(422, 'Confirm both demo medicine rows before approval');
    }
    const written = [['1-0-1', 'after_food', 10, 'drug_01'], ['1-0-0', 'before_food', 5, 'drug_09']];
    for (const [index, [frequency, food, required, drug]] of written.entries()) {
      const row = medicines.find((item) => item.row_number === index + 1);
      if (row?.frequency?.replace(/\s/g, '') !== frequency || row.food_rule !== food || row.duration_days !== 5 || row.catalog_id !== drug) {
        throw new ApiError(400, `Row ${index + 1} does not match the demo prescription`);
      }
      if (row.dispensed_quantity < required) throw new ApiError(400, `Row ${index + 1} has fewer pills than required`);
    }
    setApproved(true);
    return mockApprovedPlan;
  },
  downloadCard: (rxId, { signal } = {}) => download(rxId, card, signal),
  downloadStickers: (rxId, { signal } = {}) => download(rxId, stickers, signal),
};
