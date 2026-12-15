function decodeHex(value, size) {
  if (typeof value !== 'string' || value.length !== size * 2 || !/^[0-9a-f]+$/i.test(value)) {
    throw new Error('Invalid Ed25519 key or signature');
  }
  return Uint8Array.from(value.match(/../g), (byte) => Number.parseInt(byte, 16));
}

export async function verifyPlan({ raw_payload, signature }, publicKeyHex = import.meta.env?.VITE_ED25519_PUBLIC_KEY_HEX) {
  if (typeof raw_payload !== 'string') throw new Error('Invalid signed plan');
  const engine = globalThis.crypto.subtle;
  const key = await engine.importKey('raw', decodeHex(publicKeyHex, 32), 'Ed25519', false, ['verify']);
  const authentic = await engine.verify('Ed25519', key, decodeHex(signature, 64), new TextEncoder().encode(raw_payload));
  if (!authentic) throw new Error('Invalid plan signature');
  return JSON.parse(raw_payload);
}
