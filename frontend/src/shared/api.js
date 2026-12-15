import { request } from './apiRequest.js';

export { ApiError } from './apiRequest.js';
export const useMocks = import.meta.env.VITE_USE_MOCKS === 'true';

const live = {
  uploadPrescription(file, consent, { signal } = {}) {
    const form = new FormData();
    form.append('file', file);
    form.append('consent', String(consent));
    return request('/api/rx/upload', { form, signal });
  },
  getPrescriptionStatus(rxId, patientToken, { signal } = {}) {
    const query = new URLSearchParams({ patient_token: patientToken });
    return request(`/api/rx/${encodeURIComponent(rxId)}/status?${query}`, { signal });
  },
  claimPrescription(body, { signal, reviewerKey } = {}) {
    return request('/api/pharmacist/claim', { body, signal, reviewerKey });
  },
  getMedicineReference(catalogId, { signal, reviewerKey } = {}) {
    return request(`/api/pharmacist/catalogue/${encodeURIComponent(catalogId)}/reference`, { signal, reviewerKey });
  },
  searchMedicineDataset(name, { signal, reviewerKey } = {}) {
    return request('/api/pharmacist/catalogue/search', { body: { name }, signal, reviewerKey });
  },
  approvePrescription(body, { signal, reviewerKey } = {}) {
    return request('/api/pharmacist/approve', { body, signal, reviewerKey });
  },
  downloadCard(rxId, { signal, reviewerKey } = {}) {
    return request(`/api/rx/${encodeURIComponent(rxId)}/pdf/card`, { pdf: true, signal, reviewerKey });
  },
  downloadStickers(rxId, { signal, reviewerKey } = {}) {
    return request(`/api/rx/${encodeURIComponent(rxId)}/pdf/stickers`, { pdf: true, signal, reviewerKey });
  },
};

const mocks = useMocks ? await import('./apiMocks.js') : null;
export const api = mocks?.mockApi ?? live;
export const mockSigningPublicKey = mocks?.mockSigningPublicKey;
export const mockApprovedPlan = mocks?.mockApprovedPlan;
