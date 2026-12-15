import React from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Route, Routes } from 'react-router';
import PharmacistPortal from './pharmacist/PharmacistPortal.jsx';
import DemoClockControls from './shared/DemoClockControls.jsx';
import { api, useMocks } from './shared/api.js';
import './app.css';

function PatientShell() {
  return (
    <main className="grid min-h-dvh place-items-center bg-[#f7f6fa]">
      <h1 className="sr-only">Patient routine</h1>
      <img src="/icon-192.png" width="96" height="96" alt="" />
    </main>
  );
}

createRoot(document.getElementById('root')).render(
  <BrowserRouter>
    <Routes>
      <Route path="/" element={<PatientShell />} />
      <Route path="/pharmacist" element={<PharmacistPortal claimPrescription={api.claimPrescription} isDemo={useMocks} />} />
      <Route path="*" element={<main className="p-8"><h1>Page not found</h1><a href="/">Return to MAATRA</a></main>} />
    </Routes>
    <DemoClockControls />
  </BrowserRouter>,
);

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  navigator.serviceWorker.register('/service-worker.js').catch((error) => {
    console.error('Offline installation failed', error);
  });
}
