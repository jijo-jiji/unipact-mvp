import React, { useState } from 'react';
import { Check, CheckCircle2, Minus, Plus } from 'lucide-react';
import {
  clientSide, estimate, hasMainPackage, isOnRequest, lines, moneyRange, priceLabel, questionsFor, unitName,
} from '../utils/catalog';

const Quantity = ({ pkg, value, onChange }) => {
  const step = pkg.unit === 'HOUR' ? 0.5 : 1;
  const number = Number(value) || 0;
  const button = 'w-10 h-10 sm:w-8 sm:h-8 rounded-md border border-[rgba(10,23,72,0.15)] bg-white flex items-center justify-center text-[#0A1748] hover:border-[#00AEEF] disabled:opacity-40';
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs font-semibold text-[#5B6478]">{unitName(pkg.unit)}</span>
      <button type="button" className={button} onClick={() => onChange(Math.max(step, number - 1))} disabled={number <= step} aria-label={`Less ${pkg.name}`}><Minus size={14} /></button>
      <input type="number" min={step} max={500} step={step} value={value} onChange={(e) => onChange(e.target.value)}
        className="input w-20 text-center px-2" aria-label={`${unitName(pkg.unit)}: ${pkg.name}`} />
      <button type="button" className={button} onClick={() => onChange(Math.min(500, number + 1))} aria-label={`More ${pkg.name}`}><Plus size={14} /></button>
    </div>
  );
};

// Choose what to order: packages by group, how many, add-ons, and the questions those packages ask.
// `value` is { selected: { [package id]: quantity }, answers: { [question]: text } }.
const PackagePicker = ({ packages, value, onChange, showTalent = false, idPrefix = 'pk' }) => {
  const { selected, answers } = value;
  const main = packages.filter((p) => !p.is_addon);
  const groups = [...new Set(main.map((p) => p.group))];
  const [group, setGroup] = useState(groups[0]);
  const activeGroup = groups.includes(group) ? group : groups[0];
  const chosenMain = main.filter((p) => selected[p.id] !== undefined);
  const category = chosenMain[0]?.category;
  const addons = packages.filter((p) => p.is_addon && p.category === category);
  const questions = questionsFor(packages, selected);

  const setSelected = (next) => {
    // Add-ons only go with a package
    const keep = hasMainPackage(packages, next) ? next
      : Object.fromEntries(Object.entries(next).filter(([id]) => !packages.find((p) => p.id === Number(id))?.is_addon));
    onChange({ ...value, selected: keep });
  };
  const toggle = (pkg) => {
    const next = { ...selected };
    if (next[pkg.id] !== undefined) delete next[pkg.id];
    else if (!pkg.is_addon && category && category !== pkg.category) return setSelected({ [pkg.id]: 1 }); // one type of work per project
    else next[pkg.id] = 1;
    return setSelected(next);
  };
  const setQuantity = (pkg) => (quantity) => setSelected({ ...selected, [pkg.id]: quantity });

  const card = (pkg) => {
    const on = selected[pkg.id] !== undefined;
    const included = lines(pkg.included);
    return (
      <div key={pkg.id} className={`rounded-lg border-2 transition-colors ${on ? 'border-[#00AEEF] bg-[#00AEEF]/5' : 'border-[rgba(10,23,72,0.12)] bg-white hover:border-[#00AEEF]/50'}`}>
        <button type="button" onClick={() => toggle(pkg)} aria-pressed={on} className="w-full text-left p-4">
          <span className="flex items-start justify-between gap-3">
            <span className="font-heading font-bold text-[#0A1748]">{pkg.name}</span>
            {on && <CheckCircle2 size={18} className="text-[#00AEEF] shrink-0" />}
          </span>
          <span className="block font-heading font-extrabold text-[#0B1E63] mt-0.5">{priceLabel(pkg)}</span>
          {showTalent && pkg.price && pkg.unit !== 'PERCENT' && <span className="block text-xs text-[#5B6478]">Talent gets {priceLabel(pkg, pkg.price.talent)}</span>}
          {pkg.summary && <span className="block text-sm text-[#5B6478] mt-1">{pkg.summary}</span>}
          {included.length > 0 && (
            <span className="block mt-2 space-y-1">
              {(on ? included : included.slice(0, 3)).map((line) => (
                <span key={line} className="flex items-start gap-1.5 text-sm text-[#0A1748]"><Check size={14} className="text-[#00AEEF] shrink-0 mt-0.5" /> {line}</span>
              ))}
              {!on && included.length > 3 && <span className="block text-xs text-[#5B6478] pl-5">and {included.length - 3} more</span>}
            </span>
          )}
        </button>
        {on && pkg.unit !== 'PERCENT' && <div className="px-4 pb-4"><Quantity pkg={pkg} value={selected[pkg.id]} onChange={setQuantity(pkg)} /></div>}
      </div>
    );
  };

  const total = estimate(packages, selected);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2" role="group" aria-label="Kinds of package">
        {groups.map((name) => {
          const count = chosenMain.filter((p) => p.group === name).length;
          return (
            <button key={name} type="button" onClick={() => setGroup(name)} aria-pressed={name === activeGroup}
              className={`px-3 py-1.5 text-sm rounded-full border font-semibold transition-colors ${name === activeGroup ? 'bg-[#0B1E63] text-white border-[#0B1E63]' : 'bg-white text-[#5B6478] border-[rgba(10,23,72,0.15)] hover:text-[#0A1748]'}`}>
              {name}{count > 0 && ` (${count})`}
            </button>
          );
        })}
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-start">{main.filter((p) => p.group === activeGroup).map(card)}</div>

      {chosenMain.length > 0 && addons.length > 0 && (
        <div>
          <p className="field-label">Add-ons (optional)</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-start">{addons.map(card)}</div>
        </div>
      )}

      {questions.length > 0 && (
        <div className="space-y-3">
          <p className="field-label">A few questions <span className="font-normal text-[#5B6478]">(answer what you can)</span></p>
          {questions.map((question, i) => {
            const id = `${idPrefix}-q${i}`;
            const Field = question.length > 35 ? 'textarea' : 'input';
            return (
              <div key={question}>
                <label className="block text-sm font-medium mb-1" htmlFor={id}>{question}</label>
                <Field id={id} maxLength={1000} {...(Field === 'textarea' ? { rows: 3 } : {})} className="input" value={answers[question] || ''}
                  onChange={(e) => onChange({ ...value, answers: { ...answers, [question]: e.target.value } })} />
              </div>
            );
          })}
        </div>
      )}

      {chosenMain.length > 0 && (
        <div className="rounded-lg bg-[#F5F7FC] border border-[rgba(10,23,72,0.12)] p-4" aria-live="polite">
          <ul className="text-sm space-y-1 mb-2">
            {packages.filter((p) => selected[p.id] !== undefined).map((p) => (
              <li key={p.id} className="flex justify-between gap-3">
                <span>{p.name}{p.unit !== 'PERCENT' && ` × ${selected[p.id] || 0}`}</span>
                <span className="text-[#5B6478] whitespace-nowrap">
                  {p.unit === 'PERCENT' || !clientSide(p) ? priceLabel(p) : moneyRange(clientSide(p).map((n) => Number(n) * (Number(selected[p.id]) || 0)))}
                </span>
              </li>
            ))}
          </ul>
          <div className="flex justify-between gap-3 border-t border-[rgba(10,23,72,0.12)] pt-2">
            <strong>{total[0] === total[1] ? 'Total' : 'Estimated total'}</strong>
            <strong className="font-heading text-lg text-[#0B1E63]">{isOnRequest(packages, selected) ? 'We’ll quote you' : moneyRange(total)}</strong>
          </div>
          {showTalent && !isOnRequest(packages, selected) && <p className="text-xs text-[#5B6478] text-right">Talent gets {moneyRange(estimate(packages, selected, (p) => p.price?.talent))}</p>}
        </div>
      )}
    </div>
  );
};

export default PackagePicker;
