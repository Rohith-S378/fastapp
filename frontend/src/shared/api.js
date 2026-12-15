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
  getPrescriptionStatus(rxId, { signal } = {}) {
    return request(`/api/rx/${encodeURIComponent(rxId)}/status`, { signal });
  },
  claimPrescription(body, { signal } = {}) {
    return request('/api/pharmacist/claim', { body, signal });
  },
  approvePrescription(body, { signal } = {}) {
    return request('/api/pharmacist/approve', { body, signal });
  },
  downloadCard(rxId, { signal } = {}) {
    return request(`/api/rx/${encodeURIComponent(rxId)}/pdf/card`, { pdf: true, signal });
  },
  downloadStickers(rxId, { signal } = {}) {
    return request(`/api/rx/${encodeURIComponent(rxId)}/pdf/stickers`, { pdf: true, signal });
  },
};

const mocks = useMocks ? await import('./apiMocks.js') : null;
export const api = mocks?.mockApi ?? live;
export const mockSigningPublicKey = mocks?.mockSigningPublicKey;
export const mockApprovedPlan = mocks?.mockApprovedPlan;
