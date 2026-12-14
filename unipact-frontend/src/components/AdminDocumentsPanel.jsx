import React, { useCallback, useEffect, useState } from 'react';
import { ArrowLeft, Download, Eye, FilePlus, FileText, Loader2, Mail, Plus, X } from 'lucide-react';
import api from '../api/client';
import { useToast } from '../context/ToastContext';
import Modal from './Modal';
import PageLoader from './PageLoader';
import { formatDate, formatMoney, getErrorMessage } from '../utils/format';
import { downloadDocument, previewDocument } from '../utils/invoices';

// Documents written from UniPact's own templates. The forms are described by the API (payments/documents.py),
// so a new kind or field there appears here without a change.

const GROUPS = ['Finance', 'Projects', 'Agreements and letters'];
const ITEM_COLUMNS = [
  { name: 'description', label: 'Item' }, { name: 'details', label: 'Details (one per line)', multiline: true },
  { name: 'quantity', label: 'Qty', number: true }, { name: 'unit_price', label: 'Unit price (RM)', number: true },
];
const emptyRow = (columns) => Object.fromEntries(columns.map((c) => [c.name, c.name === 'quantity' ? '1' : '']));

const Rows = ({ field, value, onChange, invalid }) => {
  const columns = field.type === 'items' ? ITEM_COLUMNS : field.columns.map((c) => ({ ...c, number: c.type === 'money' }));
  const rows = value?.length ? value : [emptyRow(columns)];
  const setCell = (i, name, cell) => onChange(rows.map((row, j) => (j === i ? { ...row, [name]: cell } : row)));
  return (
    <div className="space-y-2">
      {rows.map((row, i) => (
        <div key={i} className={`flex items-start gap-2 p-3 rounded-lg bg-[#F5F7FC] border ${invalid ? 'border-red-300' : 'border-[rgba(10,23,72,0.08)]'}`}>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 flex-1 min-w-0">
            {columns.map((c) => {
              const props = {
                value: row[c.name] || '', onChange: (e) => setCell(i, c.name, e.target.value), placeholder: c.label,
                'aria-label': `${field.label} ${i + 1}: ${c.label}`, className: 'input',
              };
              return c.multiline ? <textarea key={c.name} rows={2} {...props} />
                : <input key={c.name} {...(c.number ? { type: 'number', min: '0', step: '0.01' } : {})} {...props} />;
            })}
          </div>
          <button type="button" onClick={() => onChange(rows.filter((_, j) => j !== i))} disabled={rows.length === 1}
            className="p-2 text-[#5B6478] hover:text-red-700 disabled:opacity-30" aria-label={`Remove ${field.label} ${i + 1}`}><X size={15} /></button>
        </div>
      ))}
      <button type="button" onClick={() => onChange([...rows, emptyRow(columns)])} className="btn-secondary btn-sm"><Plus size={13} /> Add a row</button>
    </div>
  );
};

const Field = ({ field, value, options, onChange, error }) => {
  const id = `doc-${field.name}`;
  const wide = ['textarea', 'list', 'items', 'rows'].includes(field.type);
  const props = { id, value: value || '', onChange: (e) => onChange(e.target.value), className: `input ${error ? 'border-red-400' : ''}`, placeholder: field.placeholder };
  let control;
  if (field.type === 'items' || field.type === 'rows') control = <Rows field={field} value={value} onChange={onChange} invalid={!!error} />;
  else if (wide) control = <textarea rows={field.rows || 3} {...props} />;
  else if (field.type === 'select') {
    control = (
      <select {...props}>
        <option value="">Choose…</option>
        {(options || field.options || []).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
    );
  } else {
    const type = { date: 'date', money: 'number' }[field.type] || 'text';
    control = <input type={type} {...(type === 'number' ? { min: '0', step: '0.01' } : {})} {...props} />;
  }
  return (
    <div className={wide ? 'sm:col-span-2' : ''}>
      <label className="field-label" htmlFor={id}>{field.label}{!field.required && <span className="font-normal text-[#5B6478]"> (optional)</span>}</label>
      {control}
      {field.hint && <p className="field-hint">{field.hint}</p>}
      {error && <p className="text-xs text-red-700 mt-1">{error}</p>}
    </div>
  );
};

const AdminDocumentsPanel = () => {
  const { showToast } = useToast();
  const [setup, setSetup] = useState(null); // the kinds of document, and the clients to choose from
  const [issued, setIssued] = useState([]);
  const [failed, setFailed] = useState(false);
  const [kind, setKind] = useState(null); // the one being written
  const [companyId, setCompanyId] = useState('');
  const [campaignId, setCampaignId] = useState('');
  const [values, setValues] = useState(null);
  const [options, setOptions] = useState({});
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(null);
  const [emailing, setEmailing] = useState(null);
  const [email, setEmail] = useState({ to: '', message: '' });

  const loadIssued = useCallback(async () => setIssued((await api.get('/payments/documents/')).data), []);

  useEffect(() => {
    Promise.all([api.get('/payments/documents/kinds/'), loadIssued()])
      .then(([res]) => setSetup(res.data)).catch(() => setFailed(true));
  }, [loadIssued]);

  // Fill in what the platform already knows about the client and project. Runs again when either changes.
  useEffect(() => {
    if (!kind || (kind.client === 'required' && !companyId)) return undefined;
    let current = true;
    api.get('/payments/documents/prefill/', { params: { kind: kind.kind, company_id: companyId || undefined, campaign_id: campaignId || undefined } })
      .then((res) => {
        if (!current) return;
        setValues(res.data.values);
        setOptions(res.data.options);
        setErrors({});
      })
      .catch((err) => current && showToast(getErrorMessage(err, 'Could not load the form.'), 'error'));
    return () => { current = false; };
  }, [kind, companyId, campaignId, showToast]);

  const start = (next) => {
    setKind(next);
    setCompanyId('');
    setCampaignId('');
    setValues(null);
    setOptions({});
    setErrors({});
  };

  const body = () => ({ kind: kind.kind, company_id: companyId, campaign_id: campaignId, data: values });

  const submit = async (action) => {
    setBusy(action);
    setErrors({});
    try {
      if (action === 'preview') {
        await previewDocument(body());
      } else {
        const { data: document } = await api.post('/payments/documents/', body());
        showToast(`${document.title} ${document.number} is ready.`, 'success');
        setKind(null);
        await Promise.all([loadIssued(), downloadDocument(document)]);
      }
    } catch (err) {
      const found = err.response?.status === 400 && typeof err.response.data === 'object' ? err.response.data : {};
      const messages = Object.fromEntries(Object.entries(found).map(([name, m]) => [name, Array.isArray(m) ? String(m[0]) : String(m)]));
      // Errors that don't belong to a box on this form still need to be seen
      if (found.line_items) messages.items = messages.line_items;
      setErrors(messages);
      showToast(Object.values(messages)[0] || getErrorMessage(err, 'Could not make the document.'), 'error');
    } finally {
      setBusy(null);
    }
  };

  const openEmail = (document) => {
    setEmailing(document);
    setEmail({ to: document.emailed_to || document.party_email || '', message: '' });
  };

  const sendEmail = async (e) => {
    e.preventDefault();
    setBusy('email');
    try {
      await api.post(`/payments/documents/${emailing.id}/email/`, { email: email.to, message: email.message });
      showToast(`${emailing.number} sent to ${email.to}.`, 'success');
      setEmailing(null);
      await loadIssued();
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not send it.'), 'error');
    } finally {
      setBusy(null);
    }
  };

  const cancel = async (document) => {
    if (!window.confirm(`Cancel ${document.number}? It stays in the list marked as cancelled, and its number is not used again.`)) return;
    try {
      await api.post(`/payments/documents/${document.id}/cancel/`);
      await loadIssued();
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not cancel it.'), 'error');
    }
  };

  if (failed) return <p className="card p-6 text-sm">The documents could not be loaded. Refresh the page to try again.</p>;
  if (!setup) return <PageLoader />;

  if (kind) {
    const client = setup.clients.find((c) => String(c.id) === companyId);
    return (
      <section className="card p-6 space-y-5 max-w-3xl">
        <button type="button" onClick={() => setKind(null)} className="text-sm font-semibold text-[#00729F] inline-flex items-center gap-1"><ArrowLeft size={15} /> All documents</button>
        <div>
          <h2 className="font-heading font-bold text-lg">{kind.title}</h2>
          <p className="text-sm text-[#5B6478]">{kind.about}</p>
          {kind.hint && <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 mt-3">{kind.hint}</p>}
        </div>

        {kind.client !== 'none' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="field-label" htmlFor="doc-client">Client{kind.client === 'optional' && <span className="font-normal text-[#5B6478]"> (optional)</span>}</label>
              <select id="doc-client" value={companyId} onChange={(e) => { setCompanyId(e.target.value); setCampaignId(''); }} className="input">
                <option value="">{kind.client === 'optional' ? 'Not on UniPact, I’ll type the details' : 'Choose a client…'}</option>
                {setup.clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
            {client?.projects.length > 0 && (
              <div>
                <label className="field-label" htmlFor="doc-project">Project</label>
                <select id="doc-project" value={campaignId} onChange={(e) => setCampaignId(e.target.value)} className="input">
                  <option value="">{kind.project ? 'Choose a project…' : 'None in particular'}</option>
                  {client.projects.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
                </select>
              </div>
            )}
            <p className="field-hint sm:col-span-2 !mt-0">Choose these first: changing them fills the form in again.</p>
          </div>
        )}

        {values && (
          <form onSubmit={(e) => { e.preventDefault(); submit('issue'); }} noValidate className="space-y-5 pt-5 border-t border-[rgba(10,23,72,0.08)]">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {kind.fields.map((field) => (
                <Field key={field.name} field={field} value={values[field.name]} options={options[field.name]} error={errors[field.name]}
                  onChange={(value) => setValues((v) => ({ ...v, [field.name]: value }))} />
              ))}
            </div>
            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" onClick={() => submit('preview')} disabled={!!busy} className="btn-secondary">
                {busy === 'preview' ? <Loader2 size={15} className="animate-spin" /> : <Eye size={15} />} Preview
              </button>
              <button type="submit" disabled={!!busy} className="btn-primary">
                {busy === 'issue' ? <Loader2 size={15} className="animate-spin" /> : <FileText size={15} />} Create and download
              </button>
            </div>
            <p className="field-hint text-right">Nothing is emailed until you choose Email in the list.</p>
          </form>
        )}
      </section>
    );
  }

  return (
    <div className="space-y-6">
      <section className="card p-6 space-y-5">
        <div>
          <h2 className="font-heading font-bold text-lg flex items-center gap-2"><FilePlus size={18} className="text-[#00AEEF]" /> New document</h2>
          <p className="text-sm text-[#5B6478]">In UniPact&apos;s own format. Quotations are written under Matchmaking; invoices and official receipts are made automatically.</p>
        </div>
        {GROUPS.map((group) => (
          <div key={group}>
            <h3 className="field-label">{group}</h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {setup.kinds.filter((k) => k.group === group).map((k) => (
                <button key={k.kind} type="button" onClick={() => start(k)}
                  className="text-left p-4 rounded-lg border border-[rgba(10,23,72,0.12)] bg-white hover:border-[#00AEEF] transition-colors">
                  <span className="block font-semibold text-sm text-[#0A1748]">{k.title}</span>
                  <span className="block text-xs text-[#5B6478] mt-1">{k.about}</span>
                </button>
              ))}
            </div>
          </div>
        ))}
      </section>

      <section className="card p-6">
        <h2 className="font-heading font-bold text-lg mb-3">Documents written</h2>
        {issued.length === 0 ? <p className="text-sm text-[#5B6478]">None yet.</p> : (
          <ul className="divide-y divide-[rgba(10,23,72,0.08)]">
            {issued.map((d) => (
              <li key={d.id} className="py-3 flex flex-wrap items-center justify-between gap-3 text-sm">
                <div className="min-w-0">
                  <p className={`font-semibold ${d.cancelled_at ? 'line-through text-[#5B6478]' : ''}`}>{d.title} · {d.number}</p>
                  <p className="text-xs text-[#5B6478]">
                    {d.party_name}{d.project_title ? ` · ${d.project_title}` : ''} · {formatDate(d.issued_on)}{d.amount !== null ? ` · ${formatMoney(d.amount)}` : ''}
                    {d.cancelled_at ? ' · Cancelled' : d.emailed_at ? ` · Emailed to ${d.emailed_to}` : ' · Not emailed'}
                  </p>
                </div>
                <div className="flex gap-2">
                  <button type="button" onClick={() => downloadDocument(d).catch((err) => showToast(getErrorMessage(err, 'Could not download it.'), 'error'))} className="btn-secondary btn-sm"><Download size={13} /> PDF</button>
                  {!d.cancelled_at && (
                    <>
                      <button type="button" onClick={() => openEmail(d)} className="btn-secondary btn-sm"><Mail size={13} /> Email</button>
                      <button type="button" onClick={() => cancel(d)} className="btn-secondary btn-sm" aria-label={`Cancel ${d.number}`}>Cancel</button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <Modal isOpen={!!emailing} onClose={() => setEmailing(null)} title={`Email ${emailing?.number || ''}`} subtitle={emailing?.party_name} icon={<Mail size={20} />}>
        <form onSubmit={sendEmail} className="space-y-4">
          <div>
            <label className="field-label" htmlFor="doc-email-to">Send to</label>
            <input id="doc-email-to" type="email" required value={email.to} onChange={(e) => setEmail((m) => ({ ...m, to: e.target.value }))} className="input" />
          </div>
          <div>
            <label className="field-label" htmlFor="doc-email-message">Message <span className="font-normal text-[#5B6478]">(optional)</span></label>
            <textarea id="doc-email-message" rows={4} value={email.message} onChange={(e) => setEmail((m) => ({ ...m, message: e.target.value }))} className="input"
              placeholder="Leave empty for a short standard message" />
          </div>
          <button type="submit" disabled={busy === 'email'} className="btn-primary w-full">
            {busy === 'email' ? <Loader2 size={15} className="animate-spin" /> : <Mail size={15} />} Send with the PDF attached
          </button>
        </form>
      </Modal>
    </div>
  );
};

export default AdminDocumentsPanel;
