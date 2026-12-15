import React, { useEffect, useRef, useState } from 'react';

export default function ClaimScanner({ onScan }) {
  const video = useRef(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const preview = video.current;
    let stopped = false;
    let scanner;

    async function start() {
      try {
        const { BrowserQRCodeReader } = await import('@zxing/browser');
        if (stopped) return;
        const reader = new BrowserQRCodeReader();
        scanner = await reader.decodeFromConstraints(
          { audio: false, video: { facingMode: { ideal: 'environment' } } },
          preview,
          (result, _error, controls) => {
            if (stopped || !result) return;
            stopped = true;
            controls.stop();
            onScan(result.getText());
          },
        );
        if (stopped) scanner.stop();
      } catch {
        if (!stopped) setError('Camera unavailable. Check camera permissions or enter the claim details below.');
      }
    }

    if (navigator.mediaDevices?.getUserMedia) start();
    else setError('Camera access requires a secure connection or localhost. You can still enter the claim details below.');

    return () => {
      stopped = true;
      scanner?.stop();
    };
  }, [onScan]);

  return error
    ? <p className="inline-error" role="alert">{error}</p>
    : <video className="camera-preview" ref={video} muted playsInline aria-label="Claim QR camera preview" />;
}
