import React from 'react';
import { Package } from 'lucide-react';

const UNITS = { HOUR: 'hour', MONTH: 'month' };

// What was ordered: the packages this project was made from and the answers to their questions
const PackageSummary = ({ campaign, compact = false }) => {
  const packages = campaign.package_lines || [];
  const answers = campaign.package_answers || [];
  if (packages.length === 0) return null;
  return (
    <section className={compact ? 'rounded-lg border border-[rgba(10,23,72,0.12)] p-3 text-sm' : 'card p-6 text-sm'}>
      <h2 className={`font-heading font-bold flex items-center gap-2 mb-2 ${compact ? 'text-sm' : 'text-lg'}`}><Package size={16} className="text-[#00AEEF]" /> Packages chosen</h2>
      <ul className="space-y-0.5">
        {packages.map((p, i) => <li key={i} className="font-medium">{p.name}{p.unit !== 'PERCENT' && ` × ${p.quantity}${UNITS[p.unit] ? ` ${UNITS[p.unit]}${Number(p.quantity) === 1 ? '' : 's'}` : ''}`}</li>)}
      </ul>
      {answers.length > 0 && (
        <dl className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
          {answers.map((a) => (
            <div key={a.question}>
              <dt className="text-xs text-[#5B6478]">{a.question}</dt>
              <dd className="whitespace-pre-line break-words">{a.answer}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
};

export default PackageSummary;
