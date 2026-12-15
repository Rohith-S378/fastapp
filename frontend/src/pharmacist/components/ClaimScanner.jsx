import React, { useEffect, useRef, useState } from 'react';

export default function ClaimScanner({ onScan }) {
  const video = useRef(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const preview = video.current;
    let stopped = false;
    let stream;
    let timer;

    function stop() {
      stopped = true;
      clearTimeout(timer);
      stream?.getTracks().forEach((track) => track.stop());
      if (preview.srcObject === stream) preview.srcObject = null;
    }

    async function start() {
      try {
        const { default: decode } = await import('jsqr');
        if (stopped) return;
        stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: 'environment' } } });
        if (stopped) { stop(); return; }
        preview.srcObject = stream;
        await preview.play();
        const canvas = document.createElement('canvas');
        const context = canvas.getContext('2d', { willReadFrequently: true });
        if (!context) throw new Error('Camera capture unavailable');

        function scan() {
          if (stopped) return;
          const { videoWidth, videoHeight } = preview;
          if (videoWidth && videoHeight && preview.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA) {
            const scale = Math.min(1, 640 / Math.max(videoWidth, videoHeight));
            const width = Math.max(1, Math.round(videoWidth * scale));
            const height = Math.max(1, Math.round(videoHeight * scale));
            if (canvas.width !== width) canvas.width = width;
            if (canvas.height !== height) canvas.height = height;
            context.drawImage(preview, 0, 0, width, height);
            const frame = context.getImageData(0, 0, width, height);
            const result = decode(frame.data, width, height);
            if (result) {
              stop();
              onScan(result.data);
              return;
            }
          }
          timer = setTimeout(scan, 150);
        }

        scan();
      } catch (failure) {
        if (!stopped) {
          stop();
          setError(failure?.name === 'NotAllowedError'
            ? 'Camera permission was denied. Allow camera access to retry, or enter the claim details below.'
            : 'Camera unavailable. Check that a camera is connected, or enter the claim details below.');
        }
      }
    }

    if (navigator.mediaDevices?.getUserMedia) start();
    else setError('Camera access requires a secure connection or localhost. You can still enter the claim details below.');

    return stop;
  }, [onScan]);

  return error
    ? <p className="inline-error" role="alert">{error}</p>
    : <>
        <video className="camera-preview" ref={video} muted playsInline onPlaying={() => setReady(true)}
          aria-label="Claim QR camera preview" />
        <p className="scanner-feedback" role="status">{ready ? 'Hold the claim QR in view.' : 'Starting camera…'}</p>
      </>;
}
