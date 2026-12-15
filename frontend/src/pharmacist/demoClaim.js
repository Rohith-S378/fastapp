import mock from '../../../shared/mocks/mock_conflict_gate_response.json';
import conflictCrop from './fixtures/conflict-line.jpg?inline';
import capsuleCrop from './fixtures/capsule-line.jpg?inline';
import syrupCrop from './fixtures/syrup-line.jpg?inline';

export const demoCredentials = { rx_id: mock.upload_id, claim_token: 'demo-claim-token' };

export async function claimDemo({ rx_id, claim_token }) {
  if (rx_id !== demoCredentials.rx_id || claim_token !== demoCredentials.claim_token) {
    throw new Error('Unknown demo claim');
  }

  return {
    rx_id,
    upload_status: 'flagged_conflict',
    medicines: [
      { row_number: 1, brand: 'Dolo 650', crop_base64: conflictCrop.split(',')[1],
        triage_flags: ['CONFLICT_DETECTED', 'UNVERIFIED_SCHEDULE'], requires_blind_entry: true },
      { row_number: 2, brand: 'Pan-D', crop_base64: capsuleCrop.split(',')[1],
        triage_flags: [], requires_blind_entry: true },
      { row_number: 3, brand: 'Benadryl Syrup', crop_base64: syrupCrop.split(',')[1],
        triage_flags: ['OUT_OF_SCOPE_SYRUP'], requires_blind_entry: true },
    ],
  };
}
