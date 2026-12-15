import React, { useState } from 'react';
import { AudioLines, Check } from 'lucide-react';

const options = [
  { code: 'en', name: 'English', confirm: 'Use English' },
  { code: 'ta', name: 'தமிழ்', confirm: 'தமிழைத் தேர்ந்தெடுக்கவும்' },
  { code: 'hi', name: 'हिन्दी', confirm: 'हिन्दी चुनें' },
];

export default function LanguagePicker({ current, onPreview, onChoose }) {
  const [selection, setSelection] = useState(current);
  const active = options.find((option) => option.code === selection);
  return (
    <section className="patient-stage" aria-label="Choose a language">
      <div className="patient-languages">
        {options.map(({ code, name }) => (
          <button className="patient-button language-option" lang={code} key={code} type="button"
            aria-label={name} aria-pressed={code === selection} onClick={() => { setSelection(code); onPreview(code); }}>
            <AudioLines size={40} aria-hidden="true" />
            {code === selection && <Check className="language-selected" size={18} aria-hidden="true" />}
          </button>
        ))}
      </div>
      {active && <button className="patient-button patient-primary" type="button" lang={active.code}
        aria-label={active.confirm} onClick={() => onChoose(active.code)}><Check size={30} aria-hidden="true" /></button>}
    </section>
  );
}
