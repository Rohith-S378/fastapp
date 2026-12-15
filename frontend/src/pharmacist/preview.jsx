import React from 'react';
import { createRoot } from 'react-dom/client';
import PharmacistPortal from './PharmacistPortal.jsx';
import { mockApi, mockSigningPublicKey } from '../shared/apiMocks.js';

createRoot(document.getElementById('root')).render(<PharmacistPortal {...mockApi} isDemo signingPublicKey={mockSigningPublicKey} />);
