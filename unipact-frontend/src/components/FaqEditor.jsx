import React from 'react';
import { ArrowDown, ArrowUp, Plus, Trash2 } from 'lucide-react';

// The common questions of one audience: change, add, delete and reorder. `value` is [{ q, a }].
const FaqEditor = ({ id, value, onChange }) => {
  const set = (i, part, text) => onChange(value.map((item, j) => (j === i ? { ...item, [part]: text } : item)));
  const move = (i, by) => {
    const next = [...value];
    [next[i], next[i + by]] = [next[i + by], next[i]];
    onChange(next);
  };
  const iconButton = 'w-9 h-9 inline-flex items-center justify-center rounded-md text-[#5B6478] hover:bg-white disabled:opacity-30';

  return (
    <div className="space-y-3">
      {value.map((item, i) => (
        <div key={i} className="rounded-xl border border-[rgba(10,23,72,0.12)] bg-[#F5F7FC] p-4">
          <div className="flex items-center justify-between gap-2 mb-1">
            <label className="field-label !mb-0" htmlFor={`${id}-q${i}`}>Question {i + 1}</label>
            <span className="flex">
              <button type="button" onClick={() => move(i, -1)} disabled={i === 0} className={iconButton} aria-label={`Move question ${i + 1} up`}><ArrowUp size={16} /></button>
              <button type="button" onClick={() => move(i, 1)} disabled={i === value.length - 1} className={iconButton} aria-label={`Move question ${i + 1} down`}><ArrowDown size={16} /></button>
              <button type="button" onClick={() => onChange(value.filter((_, j) => j !== i))} disabled={value.length === 1} className={`${iconButton} hover:text-red-700`} aria-label={`Delete question ${i + 1}`}><Trash2 size={16} /></button>
            </span>
          </div>
          <input id={`${id}-q${i}`} value={item.q} maxLength={150} onChange={(e) => set(i, 'q', e.target.value)} className="input bg-white font-semibold" />
          <label className="field-label mt-3" htmlFor={`${id}-a${i}`}>Answer</label>
          <textarea id={`${id}-a${i}`} rows={3} value={item.a} maxLength={800} onChange={(e) => set(i, 'a', e.target.value)} className="input bg-white" />
        </div>
      ))}
      <button type="button" onClick={() => onChange([...value, { q: '', a: '' }])} disabled={value.length >= 20} className="btn-secondary btn-sm"><Plus size={13} /> Add a question</button>
    </div>
  );
};

export default FaqEditor;
