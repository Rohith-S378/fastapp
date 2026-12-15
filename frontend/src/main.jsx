import React from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Route, Routes } from 'react-router';
import PharmacistPortal from './pharmacist/PharmacistPortal.jsx';
import PatientApp from './patient/PatientApp.jsx';
import DemoClockControls from './shared/DemoClockControls.jsx';
import { api, mockSigningPublicKey, useMocks } from './shared/api.js';
import './app.css';

createRoot(document.getElementById('root')).render(
  <BrowserRouter>
    <Routes>
      <Route path="/" element={<PatientApp />} />
      <Route path="/pharmacist" element={<PharmacistPortal isDemo={useMocks} signingPublicKey={mockSigningPublicKey} {...api} />} />
      <Route path="*" element={<main className="p-8"><h1>Page not found</h1><a href="/">Return to MAATRA</a></main>} />
    </Routes>
    {useMocks && <DemoClockControls />}
  </BrowserRouter>,
);

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  navigator.serviceWorker.register('/service-worker.js').catch((error) => {
    console.error('Offline installation failed', error);
  });
}
