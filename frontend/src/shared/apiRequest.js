export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

const base = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

export async function request(path, { form, body, pdf = false, signal, reviewerKey } = {}) {
  const headers = { Accept: pdf ? 'application/pdf' : 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (reviewerKey) headers.Authorization = `Bearer ${reviewerKey}`;
  const response = await fetch(base + path, {
    method: form || body !== undefined ? 'POST' : 'GET',
    body: form || (body !== undefined ? JSON.stringify(body) : undefined),
    headers,
    cache: 'no-store',
    signal,
  });
  const contentType = response.headers.get('content-type') || '';
  if (!response.ok) {
    const error = contentType.includes('application/json') ? await response.json().catch(() => null) : null;
    throw new ApiError(response.status, typeof error?.detail === 'string' ? error.detail : `Request failed (${response.status})`);
  }
  if (!contentType.includes(pdf ? 'application/pdf' : 'application/json')) {
    throw new ApiError(response.status, 'The server returned an unexpected response format');
  }
  return pdf ? response.blob() : response.json();
}
