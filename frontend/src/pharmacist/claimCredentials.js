const CREDENTIAL = /^[A-Za-z0-9_-]{1,128}$/;

export function claimCredentials(rxId, claimToken) {
  if (typeof rxId !== 'string' || typeof claimToken !== 'string') return null;
  const rx_id = rxId.trim();
  const claim_token = claimToken.trim();
  return CREDENTIAL.test(rx_id) && CREDENTIAL.test(claim_token) ? { rx_id, claim_token } : null;
}

export function parseClaimQr(value) {
  try {
    const payload = JSON.parse(value);
    return claimCredentials(payload?.rx_id, payload?.claim_token);
  } catch {
    try {
      const { protocol, searchParams } = new URL(value);
      if (!['https:', 'http:'].includes(protocol)) return null;
      return claimCredentials(searchParams.get('rx_id'), searchParams.get('claim_token'));
    } catch {
      return null;
    }
  }
}
