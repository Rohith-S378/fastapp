export const languages = ['en', 'ta', 'hi'];

const chimes = { due: [523.25, 659.25, 783.99], repeat: [440, 293.66] };

function playSource(source, output, signal, stopAt) {
  if (signal.aborted) return Promise.resolve();
  return new Promise((resolve) => {
    function finish() {
      signal.removeEventListener('abort', stop);
      source.disconnect();
      resolve();
    }
    function stop() { source.stop(); }
    source.onended = finish;
    source.connect(output);
    signal.addEventListener('abort', stop, { once: true });
    source.start();
    if (stopAt !== undefined) source.stop(stopAt);
  });
}

async function playChime(context, kind, signal) {
  for (const frequency of chimes[kind] ?? []) {
    if (signal.aborted) return;
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    const start = context.currentTime;
    oscillator.frequency.value = frequency;
    gain.gain.setValueAtTime(.0001, start);
    gain.gain.exponentialRampToValueAtTime(.14, start + .015);
    gain.gain.exponentialRampToValueAtTime(.0001, start + .18);
    gain.connect(context.destination);
    await playSource(oscillator, gain, signal, start + .18);
    gain.disconnect();
  }
}

export function createAudioPlayer() {
  let context;
  let controller;

  function stop() { controller?.abort(); }

  async function play(language, clips, cue) {
    if (!languages.includes(language) || clips.some((clip) => !/^[a-z0-9_]+$/.test(clip))) {
      throw new Error('Invalid patient audio');
    }
    stop();
    controller = new AbortController();
    const { signal } = controller;
    context ??= new AudioContext();
    try {
      if (context.state === 'suspended') await context.resume();
      await playChime(context, cue, signal);
      for (const clip of clips) {
        if (signal.aborted) return;
        const response = await fetch(`/audio/${language}/${clip}.mp3`, { signal });
        if (!response.ok) throw new Error('Patient audio is unavailable');
        const buffer = await context.decodeAudioData(await response.arrayBuffer());
        if (signal.aborted) return;
        const source = context.createBufferSource();
        source.buffer = buffer;
        await playSource(source, context.destination, signal);
      }
    } catch (error) {
      if (!signal.aborted) throw error;
    }
  }

  return {
    play,
    stop,
    dispose() {
      stop();
      if (context && context.state !== 'closed') void context.close();
    },
  };
}
