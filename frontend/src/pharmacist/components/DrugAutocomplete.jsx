import React, { useId, useState } from 'react';
import { Search } from 'lucide-react';
import catalogue from '../../../../shared/catalog/indian_drugs_catalog.json';

function normalize(value) {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
}

const drugs = catalogue.map((drug) => ({
  ...drug,
  searchText: normalize([drug.brand_name, drug.generic_name, ...drug.aliases, drug.strength, drug.form].join(' ')),
}));

export default function DrugAutocomplete({ catalogId, onSelect }) {
  const id = useId();
  const [selected, setSelected] = useState(() => drugs.find((drug) => drug.id === catalogId));
  const [query, setQuery] = useState(() => selected?.brand_name ?? '');
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const terms = normalize(query).split(' ').filter(Boolean);
  const matches = drugs.filter((drug) => terms.every((term) => drug.searchText.includes(term))).slice(0, 8);
  const showList = open && matches.length > 0;

  function choose(drug) {
    setSelected(drug);
    setQuery(drug.brand_name);
    setActive(-1);
    setOpen(false);
    onSelect?.(drug);
  }

  function onKeyDown(event) {
    if (event.key === 'Escape' && open) {
      setOpen(false);
      setActive(-1);
    } else if (matches.length > 0 && ['ArrowDown', 'ArrowUp'].includes(event.key)) {
      event.preventDefault();
      setOpen(true);
      const last = matches.length - 1;
      setActive(event.key === 'ArrowDown' ? (active + 1) % matches.length : active <= 0 ? last : active - 1);
    } else if (event.key === 'Enter' && showList && matches[active]) {
      event.preventDefault();
      choose(matches[active]);
    }
  }

  return (
    <div className="drug-autocomplete">
      <label className="field-label" htmlFor={id}>Catalogue medicine</label>
      <div className="drug-field">
        <Search size={17} aria-hidden="true" />
        <input id={id} role="combobox" autoComplete="off" aria-autocomplete="list" aria-expanded={showList}
          aria-controls={showList ? `${id}-choices` : undefined} value={query} placeholder="Search brand or generic name"
          aria-activedescendant={showList && matches[active] ? `${id}-${matches[active].id}` : undefined}
          onChange={(event) => { setQuery(event.target.value); setSelected(undefined); setOpen(true); setActive(-1); onSelect?.(null); }}
          onFocus={() => setOpen(true)} onBlur={() => { setOpen(false); setActive(-1); }} onKeyDown={onKeyDown} />
      </div>
      {showList && (
        <ul className="drug-options" id={`${id}-choices`} role="listbox" aria-label="Catalogue matches">
          {matches.map((drug, index) => (
            <li id={`${id}-${drug.id}`} key={drug.id} role="option" aria-selected={active === index}
              onPointerDown={(event) => event.preventDefault()} onClick={() => choose(drug)}>
              <strong>{drug.brand_name}</strong>
              <span>{drug.generic_name} · {drug.strength} · {drug.form}</span>
            </li>
          ))}
        </ul>
      )}
      {open && !matches.length && <p className="field-feedback" role="status">No matching medicines.</p>}
      {selected && (
        <dl className="drug-details" aria-label="Selected medicine details">
          <div><dt>Generic</dt><dd>{selected.generic_name}</dd></div>
          <div><dt>Strength</dt><dd>{selected.strength}</dd></div>
          <div><dt>Form</dt><dd>{selected.form}</dd></div>
        </dl>
      )}
    </div>
  );
}
