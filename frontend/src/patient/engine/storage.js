export const DATABASE = 'maatra-patient';
const table = 'routine';

function open() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(table);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function access(scope, change) {
  const db = await open();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction(table, change ? 'readwrite' : 'readonly');
      const store = transaction.objectStore(table);
      let value;
      let error;
      const request = store.get(scope);
      request.onsuccess = () => {
        try {
          value = request.result ?? null;
          if (change) {
            value = change(value);
            store.put(value, scope);
          }
        } catch (failure) {
          error = failure;
          transaction.abort();
        }
      };
      transaction.oncomplete = () => resolve(value);
      transaction.onabort = () => reject(error ?? transaction.error);
    });
  } finally { db.close(); }
}

export const readRoutine = (scope) => access(scope);

export function saveRoutine(scope, envelope, planId, demoStart) {
  return access(scope, (current) => ({
    envelope: { raw_payload: envelope.raw_payload, signature: envelope.signature }, planId, demoStart,
    log: current?.planId === planId && current.demoStart === demoStart ? current.log : {},
  }));
}

export function changeAdherence(scope, envelope, update) {
  return access(scope, (current) => {
    if (current?.envelope.signature !== envelope.signature || current.envelope.raw_payload !== envelope.raw_payload) {
      throw new Error('The active plan changed');
    }
    return { ...current, log: update({ ...current.log }) };
  });
}
