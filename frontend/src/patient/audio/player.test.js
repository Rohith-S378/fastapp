import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createAudioPlayer } from './player.js';

test('patient audio fetches and plays one clip at a time in the chosen language', async (context) => {
  const events = [];
  const original = globalThis.AudioContext;
  globalThis.AudioContext = class {
    state = 'running';
    destination = {};
    close = async () => {};
    decodeAudioData = async (buffer) => buffer;
    createBufferSource() {
      return {
        connect() {},
        disconnect() {},
        start() {
          events.push('start');
          queueMicrotask(() => { events.push('end'); this.onended(); });
        },
      };
    }
  };
  context.after(() => { globalThis.AudioContext = original; });
  context.mock.method(globalThis, 'fetch', async (path) => {
    events.push(path);
    return new Response(new Uint8Array([1]));
  });

  const player = createAudioPlayer();
  await player.play('ta', ['slot_morning', 'id_blue_circle']);
  assert.deepEqual(events, [
    '/audio/ta/slot_morning.mp3', 'start', 'end', '/audio/ta/id_blue_circle.mp3', 'start', 'end',
  ]);
  await assert.rejects(player.play('ta', ['../private']), /Invalid patient audio/);
  player.dispose();
});
