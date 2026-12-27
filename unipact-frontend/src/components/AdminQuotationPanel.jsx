import React, { useCallback, useEffect, useState } from 'react';
import { Download, FileText, Loader2, Pencil, Plus, Send, X } from 'lucide-react';
import api from '../api/client';
import { useToast } from '../context/ToastContext';
import StatusBadge from './StatusBadge';
import { formatDate, formatMoney, getErrorMessage } from '../utils/format';
import { downloadQuotation } from '../utils/invoices';
import { moneyRange, parseMilestones } from '../utils/catalog';

const STATUS_LABELS = { DRAFT: 'Draft', SENT: 'Sent', ACCEPTED: 'Accepted', CHANGES_REQUESTED: 'Changes asked', SUPERSEDED: 'Replaced' };
const daysFromNow = (days) => new Date(Date.now() + days * 864e5).toISOString().slice(0, 10);
const cents = (n) => Math.round((n + Number.EPSILON) * 100) / 100;
const emptyLine = () => ({ description: '', details: '', quantity: '1', unit_price: '', talent_rate: '' });
// `usual` holds the admin settings a new quotation starts from
const emptyForm = (usual, type) => ({
  lines: [emptyLine()],
  discount: '',
  payment_terms: 'SINGLE',
  milestones: parseMilestones(usual[type === 'SOFTWARE_DEVELOPMENT' ? 'milestones_software' : 'milestones_marketing']),
  valid_until: daysFromNow(usual.quotation_valid_days),
  included: '',
  excluded: usual.quotation_excluded.join('\n'),
  client_needs: '',
  delivery: '',
  scope_notes: '',
  prepared_by: '',
});

// A revision starts from the quotation it replaces, so only what changed needs typing
const formFrom = (q, usual, type) => ({
  ...emptyForm(usual, type),
  lines: q.line_items.map((l, i) => ({ ...emptyLine(), ...l, talent_rate: q.talent_rates?.[i] ?? '' })),
  // A draft is edited in place, so it keeps its own date
  ...(q.status === 'DRAFT' ? { valid_until: q.valid_until } : {}),
  client_needs: q.client_needs, delivery: q.delivery,
  discount: Number(q.discount) ? q.discount : '',
  payment_terms: q.payment_terms,
  ...(q.milestones.length ? { milestones: q.milestones } : {}),
  included: q.included, excluded: q.excluded, scope_notes: q.scope_notes, prepared_by: q.prepared_by,
});

// Admins price a project after meeting the client, before matching students: write a quotation, send it,
// see the client's answer (accepted with a PO, or asking for changes), and write a revision if needed.
const AdminQuotationPanel = ({ campaign, onQuotationsLoaded }) => {
  const { showToast } = useToast();
  const [quotations, setQuotations] = useState([]);
  const [form, setForm] = useState(null); // null = not writing one
  const [editingId, setEditingId] = useState(null); // the draft being edited, if any
  const [usual, setUsual] = useState({ markup_percent: '40', quotation_valid_days: 30, quotation_excluded: [],
    milestones_software: ['Design: 40%', 'Build and launch: 60%'], milestones_marketing: ['First draft: 40%', 'Final delivery: 60%'] });
  const [busy, setBusy] = useState(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get(`/campaigns/${campaign.id}/`);
      setQuotations(res.data.quotations || []);
      onQuotationsLoaded?.(res.data.quotations || []);
    } catch {
      setQuotations([]);
    }
  }, [campaign.id, onQuotationsLoaded]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    api.get('/catalog/settings/').then((res) => setUsual(Object.fromEntries(res.data.map((s) => [s.key, s.value])))).catch(() => {});
  }, []);

  if (campaign.is_volunteer || campaign.is_match_finalized) return null;

  const subtotal = form ? form.lines.reduce((sum, l) => sum + (Number(l.quantity) || 0) * (Number(l.unit_price) || 0), 0) : 0;
  const total = subtotal - (Number(form?.discount) || 0);
  const markup = Number(usual.markup_percent);
  // A line without a talent rate gets the one its price works back to, as the API does when saving
  const talentRate = (l) => (l.talent_rate !== '' ? Number(l.talent_rate) : cents(Number(l.unit_price) / (1 + markup / 100)));
  const talentPay = form ? cents(form.lines.reduce((sum, l) => sum + cents((Number(l.quantity) || 0) * talentRate(l)), 0)) : 0;
  const milestoneTotal = form ? form.milestones.reduce((sum, m) => sum + (Number(m.percentage) || 0), 0) : 0;
  const setLine = (i, field, value) => setForm((f) => ({ ...f, lines: f.lines.map((l, j) => (j === i ? { ...l, [field]: value } : l)) }));
  const setMilestone = (i, field, value) => setForm((f) => ({ ...f, milestones: f.milestones.map((m, j) => (j === i ? { ...m, [field]: value } : m)) }));

  const save = async (send) => {
    setBusy(send ? 'send' : 'save');
    try {
      const payload = {
        campaign_id: campaign.id,
        line_items: form.lines,
        discount: form.discount,
        payment_terms: form.payment_terms,
        milestones: form.payment_terms === 'MILESTONES' ? form.milestones : [],
        valid_until: form.valid_until,
        included: form.included,
        excluded: form.excluded,
        client_needs: form.client_needs,
        delivery: form.delivery,
        scope_notes: form.scope_notes,
        prepared_by: form.prepared_by,
      };
      if (editingId) {
        await api.patch(`/payments/quotations/${editingId}/`, payload);
        if (send) await api.post(`/payments/quotations/${editingId}/send/`);
      } else await api.post('/payments/quotations/', { ...payload, send });
      showToast(send ? 'Quotation sent to the client.' : 'Draft saved.', 'success');
      setForm(null);
      await load();
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not save the quotation.'), 'error');
    } finally {
      setBusy(null);
    }
  };

  const sendDraft = async (quotation) => {
    setBusy(`send-${quotation.id}`);
    try {
      await api.post(`/payments/quotations/${quotation.id}/send/`);
      showToast('Quotation sent to the client.', 'success');
      await load();
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not send the quotation.'), 'error');
    } finally {
      setBusy(null);
    }
  };

  const accepted = quotations.find((q) => q.status === 'ACCEPTED');
  const open = quotations.find((q) => ['DRAFT', 'SENT', 'CHANGES_REQUESTED'].includes(q.status));

  return (
    <div className="pt-4 border-t border-[rgba(10,23,72,0.08)] space-y-3">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <h3 className="font-semibold flex items-center gap-2"><FileText size={15} className="text-[#00AEEF]" /> Quotation</h3>
        {!form && !accepted && (
          <button type="button" onClick={() => { setEditingId(open?.status === 'DRAFT' ? open.id : null); setForm(open ? formFrom(open, usual, campaign.type) : emptyForm(usual, campaign.type)); }} className="btn-secondary btn-sm">
            {open?.status === 'DRAFT' ? <><Pencil size={13} /> Check and edit the draft</> : <><Plus size={13} /> {open ? 'Write a revision' : 'New quotation'}</>}
          </button>
        )}
      </div>
      {!accepted && !form && (
        <p className="text-xs text-[#5B6478]">After meeting the client, send them a quotation. Students can be matched once the client accepts it.</p>
      )}

      {quotations.filter((q) => q.status !== 'SUPERSEDED' && !(form && q.id === editingId)).map((q) => (
        <div key={q.id} className="p-3 rounded-lg bg-[#F5F7FC] border border-[rgba(10,23,72,0.08)] text-sm space-y-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold">{q.number || 'Draft'} · {formatMoney(q.total)} · {q.payment_terms === 'MILESTONES' ? 'by milestone' : 'one payment'}</span>
            <StatusBadge status={q.status === 'ACCEPTED' ? 'APPROVED' : q.status === 'CHANGES_REQUESTED' ? 'REVISION_REQUESTED' : 'PENDING'} label={STATUS_LABELS[q.status]} />
          </div>
          {q.talent_pay !== null && q.talent_pay !== undefined && <p className="text-xs text-[#5B6478]">Talent gets {formatMoney(q.talent_pay)} · UniPact keeps {formatMoney(Number(q.total) - Number(q.talent_pay))} (only admins see this)</p>}
          {q.status === 'DRAFT' && campaign.package_lines?.length > 0 && <p className="text-xs text-amber-800">Filled in from the packages the client chose. Check it, then send it.</p>}
          {q.status === 'ACCEPTED' && (
            <p className="text-xs text-[#5B6478]">Accepted by {q.accepted_name} on {formatDate(q.responded_at)}{q.po_number ? ` · PO ${q.po_number}` : ' · no PO'}
              {q.po_document && <> · <a href={q.po_document} target="_blank" rel="noreferrer" className="text-[#00729F] underline">PO document</a></>}</p>
          )}
          {q.status === 'CHANGES_REQUESTED' && <p className="text-xs text-amber-800">Client asked: &ldquo;{q.change_request}&rdquo;</p>}
          {q.status === 'SENT' && <p className="text-xs text-[#5B6478]">Sent {formatDate(q.sent_at)}, valid until {formatDate(q.valid_until)}. Waiting for the client.</p>}
          <div className="flex flex-wrap gap-2 pt-1">
            <button type="button" onClick={() => downloadQuotation(q).catch((err) => showToast(getErrorMessage(err, 'Could not download it.'), 'error'))} className="btn-secondary btn-sm">
              <Download size={13} /> PDF
            </button>
            {q.status === 'DRAFT' && (
              <button type="button" onClick={() => sendDraft(q)} disabled={!!busy} className="btn-primary btn-sm">
                {busy === `send-${q.id}` ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />} Send to client
              </button>
            )}
          </div>
        </div>
      ))}

      {form && (
        <div className="p-4 rounded-lg border border-[#00AEEF]/40 bg-white space-y-4">
          <div className="space-y-2">
            <p className="field-label">Lines</p>
            {form.lines.map((line, i) => {
              const range = campaign.package_lines?.find((l) => line.description.startsWith(l.name) && Number(l.client_price_min) < Number(l.client_price));
              return (
              <div key={i} className="grid grid-cols-[4rem_1fr_1fr_auto] gap-2 items-end border-b border-[rgba(10,23,72,0.08)] pb-3">
                <input value={line.description} onChange={(e) => setLine(i, 'description', e.target.value)} placeholder="e.g. Booking website" aria-label={`Line ${i + 1} description`} className="input col-span-4" />
                <label className="text-xs text-[#5B6478]">Qty
                  <input type="number" min="0.01" step="0.01" value={line.quantity} onChange={(e) => setLine(i, 'quantity', e.target.value)} aria-label={`Line ${i + 1} quantity`} className="input" /></label>
                <label className="text-xs text-[#5B6478]">Talent rate
                  <input type="number" min="0" step="0.01" value={line.talent_rate} placeholder={line.unit_price ? String(talentRate(line)) : 'RM'} aria-label={`Line ${i + 1} talent rate`} className="input"
                    onChange={(e) => {
                      // Typing the talent rate fills in the client's price; the price can still be changed after
                      const rate = e.target.value;
                      setForm((f) => ({ ...f, lines: f.lines.map((l, j) => (j === i ? { ...l, talent_rate: rate, ...(rate === '' ? {} : { unit_price: String(cents(Number(rate) * (1 + markup / 100))) }) } : l)) }));
                    }} /></label>
                <label className="text-xs text-[#5B6478]">Client price
                  <input type="number" min="0" step="0.01" value={line.unit_price} onChange={(e) => setLine(i, 'unit_price', e.target.value)} placeholder="RM" aria-label={`Line ${i + 1} unit price`} className="input" /></label>
                <button type="button" onClick={() => setForm((f) => ({ ...f, lines: f.lines.filter((_, j) => j !== i) }))} disabled={form.lines.length === 1} className="p-2 text-[#5B6478] hover:text-red-700 disabled:opacity-30" aria-label="Remove line"><X size={15} /></button>
                <textarea rows={2} value={line.details} onChange={(e) => setLine(i, 'details', e.target.value)} placeholder="Details, one per line (optional)" aria-label={`Line ${i + 1} details`} className="input col-span-4" />
                {range && <p className="text-xs text-amber-800 col-span-4">This package is {moneyRange([range.client_price_min, range.client_price])}. The highest is filled in: set the final price.</p>}
              </div>
              );
            })}
            <div className="flex justify-between items-center">
              <button type="button" onClick={() => setForm((f) => ({ ...f, lines: [...f.lines, emptyLine()] }))} className="btn-secondary btn-sm"><Plus size={13} /> Add a line</button>
              <span className="text-sm">Total <strong className="text-[#0B1E63]">{formatMoney(total)}</strong> <span className="text-xs text-[#5B6478]">(no SST)</span></span>
            </div>
            <p className={`text-xs text-right ${talentPay > total ? 'text-red-700 font-semibold' : 'text-[#5B6478]'}`}>
              {talentPay > total ? `The talent would get ${formatMoney(talentPay)}, more than the client pays.` : `Talent gets ${formatMoney(talentPay)} · UniPact keeps ${formatMoney(total - talentPay)}. The client never sees this line.`}
            </p>
          </div>

          <fieldset>
            <legend className="field-label">Payment</legend>
            <div className="flex flex-wrap gap-4 text-sm">
              <label className="flex items-center gap-2"><input type="radio" checked={form.payment_terms === 'SINGLE'} onChange={() => setForm((f) => ({ ...f, payment_terms: 'SINGLE' }))} className="accent-[#00AEEF]" /> One payment before work starts (small jobs)</label>
              <label className="flex items-center gap-2"><input type="radio" checked={form.payment_terms === 'MILESTONES'} onChange={() => setForm((f) => ({ ...f, payment_terms: 'MILESTONES' }))} className="accent-[#00AEEF]" /> Milestone by milestone</label>
            </div>
          </fieldset>

          {form.payment_terms === 'MILESTONES' && (
            <div className="space-y-2">
              {form.milestones.map((m, i) => (
                <div key={i} className="grid grid-cols-[1fr_5.5rem_auto] gap-2 items-center">
                  <input value={m.title} onChange={(e) => setMilestone(i, 'title', e.target.value)} placeholder={`Milestone ${i + 1}`} aria-label={`Milestone ${i + 1} title`} className="input" />
                  <input type="number" min="0.01" step="0.01" value={m.percentage} onChange={(e) => setMilestone(i, 'percentage', e.target.value)} aria-label={`Milestone ${i + 1} percentage`} className="input" />
                  <button type="button" onClick={() => setForm((f) => ({ ...f, milestones: f.milestones.filter((_, j) => j !== i) }))} disabled={form.milestones.length <= 2} className="p-2 text-[#5B6478] hover:text-red-700 disabled:opacity-30" aria-label="Remove milestone"><X size={15} /></button>
                </div>
              ))}
              <div className="flex justify-between items-center">
                <button type="button" onClick={() => setForm((f) => ({ ...f, milestones: [...f.milestones, { title: '', percentage: '' }] }))} className="btn-secondary btn-sm"><Plus size={13} /> Add a milestone</button>
                <span className={`text-sm font-medium ${Math.round(milestoneTotal * 100) / 100 === 100 ? 'text-emerald-700' : 'text-amber-700'}`}>{Math.round(milestoneTotal * 100) / 100}% of 100%</span>
              </div>
              <p className="field-hint">Each milestone is invoiced, and must be paid, before work on it starts.</p>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="field-label" htmlFor="q-valid">Valid until</label>
              <input id="q-valid" type="date" value={form.valid_until} onChange={(e) => setForm((f) => ({ ...f, valid_until: e.target.value }))} className="input" />
            </div>
            <div>
              <label className="field-label" htmlFor="q-discount">Discount (RM, optional)</label>
              <input id="q-discount" type="number" min="0" step="0.01" value={form.discount} onChange={(e) => setForm((f) => ({ ...f, discount: e.target.value }))} className="input" />
            </div>
            <div>
              <label className="field-label" htmlFor="q-prepared">Prepared by</label>
              <input id="q-prepared" value={form.prepared_by} onChange={(e) => setForm((f) => ({ ...f, prepared_by: e.target.value }))} className="input" placeholder="Your name" />
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="field-label" htmlFor="q-included">Included (one per line)</label>
              <textarea id="q-included" rows={3} value={form.included} onChange={(e) => setForm((f) => ({ ...f, included: e.target.value }))} className="input" />
            </div>
            <div>
              <label className="field-label" htmlFor="q-excluded">Not included (one per line)</label>
              <textarea id="q-excluded" rows={3} value={form.excluded} onChange={(e) => setForm((f) => ({ ...f, excluded: e.target.value }))} className="input" placeholder="e.g. third-party subscriptions, ad spend" />
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="field-label" htmlFor="q-needs">What we need from the client to start (one per line)</label>
              <textarea id="q-needs" rows={2} value={form.client_needs} onChange={(e) => setForm((f) => ({ ...f, client_needs: e.target.value }))} className="input" placeholder="e.g. Event tentative" />
            </div>
            <div>
              <label className="field-label" htmlFor="q-delivery">Delivery</label>
              <textarea id="q-delivery" rows={2} value={form.delivery} onChange={(e) => setForm((f) => ({ ...f, delivery: e.target.value }))} className="input" placeholder="e.g. Ready within 2 working days after the event ends." />
            </div>
          </div>
          <div>
            <label className="field-label" htmlFor="q-scope">Other notes (shown on the quotation, optional)</label>
            <textarea id="q-scope" rows={2} value={form.scope_notes} onChange={(e) => setForm((f) => ({ ...f, scope_notes: e.target.value }))} className="input" placeholder="Assumptions agreed in the meeting" />
          </div>

          <div className="flex flex-wrap justify-end gap-2">
            <button type="button" onClick={() => setForm(null)} disabled={!!busy} className="btn-secondary btn-sm">Cancel</button>
            <button type="button" onClick={() => save(false)} disabled={!!busy} className="btn-secondary btn-sm">{busy === 'save' && <Loader2 size={13} className="animate-spin" />} Save draft</button>
            <button type="button" onClick={() => save(true)} disabled={!!busy} className="btn-primary btn-sm">{busy === 'send' ? <Loader2 size={13} className="animate-spin" /> : <Send size={13} />} Send to client</button>
          </div>
        </div>
      )}
    </div>
  );
};

export default AdminQuotationPanel;
