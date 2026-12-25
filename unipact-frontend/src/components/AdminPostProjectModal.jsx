import React, { useEffect, useState } from 'react';
import { AlertCircle, FolderPlus, Loader2, Search } from 'lucide-react';
import api from '../api/client';
import Modal from './Modal';
import PackagePicker from './PackagePicker';
import { hasMainPackage, isOnRequest, packagePayload } from '../utils/catalog';
import { campaignTypeLabel, getErrorMessage } from '../utils/format';

const TYPES = ['DIGITAL_MARKETING', 'SOFTWARE_DEVELOPMENT', 'BRAND_AMBASSADOR', 'TALENT_BOUNTY'];

const EMPTY = { title: '', type: 'DIGITAL_MARKETING', description: '', budget: '', deadline: '' };

// The first message the server gave for each field, so it can sit under that field
const fieldErrors = (data) => Object.fromEntries(
  Object.entries(data && typeof data === 'object' ? data : {})
    .filter(([, value]) => Array.isArray(value))
    .map(([field, value]) => [field, String(value[0])]),
);

// Concierge clients: the client told UniPact what they need by WhatsApp or a call, and an admin posts it
// for them. It goes straight to "Needs match", the same as a project the client posted themselves.
const AdminPostProjectModal = ({ initialClient = null, onClose, onPosted }) => {
  const [client, setClient] = useState(initialClient); // { id (user id), name }
  const [search, setSearch] = useState('');
  const [matches, setMatches] = useState([]);
  const [searching, setSearching] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [packages, setPackages] = useState([]);
  const [mode, setMode] = useState('package'); // 'package', or 'custom' for anything else
  const [order, setOrder] = useState({ selected: {}, answers: {} });
  const [errors, setErrors] = useState({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get('/catalog/packages/')
      .then((res) => {
        const onSale = res.data.filter((p) => p.is_active);
        setPackages(onSale);
        if (!onSale.some((p) => !p.is_addon)) setMode('custom');
      })
      .catch(() => setMode('custom'));
  }, []);
  const byPackage = mode === 'package';
  const needsBudget = !byPackage || isOnRequest(packages, order.selected);

  useEffect(() => {
    if (client) return undefined;
    let cancelled = false;
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const params = { role: 'COMPANY' };
        if (search.trim()) params.search = search.trim();
        const res = await api.get('/users/admin/entities/', { params });
        if (!cancelled) setMatches(res.data.results || []);
      } catch {
        if (!cancelled) setMatches([]);
      } finally {
        if (!cancelled) setSearching(false);
      }
    }, 300);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [search, client]);

  const set = (field) => (e) => {
    setForm((f) => ({ ...f, [field]: e.target.value }));
    setErrors((errs) => ({ ...errs, [field]: undefined }));
  };

  const close = () => { if (!busy) onClose(); };

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    const missing = {};
    if (!client) missing.client_user_id = 'Choose the client this project is for.';
    if (byPackage && !hasMainPackage(packages, order.selected)) missing.packages = 'Choose at least one package.';
    if (!byPackage && !form.title.trim()) missing.title = 'Give the project a name.';
    if (!byPackage && !form.description.trim()) missing.description = 'Write what the client needs.';
    if (needsBudget && !(Number(form.budget) > 0)) missing.budget = 'Enter the project fee in ringgit.';
    if (Object.keys(missing).length) return setErrors(missing);

    setBusy(true);
    setErrors({});
    try {
      const res = await api.post('/campaigns/', {
        client_user_id: client.id,
        title: form.title.trim(),
        description: form.description.trim(),
        deadline: form.deadline || null,
        ...(needsBudget ? { budget: form.budget } : {}),
        ...(byPackage ? packagePayload(packages, order) : { type: form.type }),
      });
      onPosted?.(res.data);
    } catch (err) {
      const byField = fieldErrors(err.response?.data);
      if (Object.keys(byField).length) setErrors(byField);
      else setError(getErrorMessage(err, 'Could not post this project.'));
    } finally {
      setBusy(false);
    }
  };

  const fieldError = (field) => errors[field] && <p className="text-xs text-red-700 mt-1" role="alert">{errors[field]}</p>;

  return (
    <Modal isOpen onClose={close} dismissible={!busy} maxWidth="max-w-2xl" icon={<FolderPlus size={20} />}
      title="Post a project for a client" subtitle="For a client who told us what they need by WhatsApp or a call. It goes straight to matching.">
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error && <div className="alert-error" role="alert"><AlertCircle size={16} className="shrink-0 mt-0.5" /> <span>{error}</span></div>}

        <div>
          <span className="field-label">Client</span>
          {client ? (
            <div className="flex items-center justify-between gap-3 p-3 rounded-lg border border-[rgba(10,23,72,0.12)] bg-[#F5F7FC]">
              <span className="font-semibold text-[#0A1748]">{client.name}</span>
              <button type="button" onClick={() => { setClient(null); setSearch(''); }} className="text-xs font-semibold text-[#00729F] hover:underline">
                Change
              </button>
            </div>
          ) : (
            <>
              <div className="relative">
                <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#5B6478]" />
                <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} className="input pl-9"
                  placeholder="Search clients by name or email" aria-label="Search clients" autoComplete="off" />
              </div>
              <ul className="mt-2 max-h-44 overflow-y-auto divide-y divide-[rgba(10,23,72,0.08)] border border-[rgba(10,23,72,0.12)] rounded-lg">
                {searching && matches.length === 0 && (
                  <li className="p-3 text-sm text-[#5B6478]"><Loader2 size={14} className="animate-spin inline mr-2" /> Searching…</li>
                )}
                {!searching && matches.length === 0 && (
                  <li className="p-3 text-sm text-[#5B6478]">No clients found. Create their account first from Users.</li>
                )}
                {matches.map((m) => (
                  <li key={m.id}>
                    <button type="button" onClick={() => { setClient({ id: m.id, name: m.entity_name }); setErrors((errs) => ({ ...errs, client_user_id: undefined })); }}
                      className="w-full text-left p-3 hover:bg-[#F5F7FC]">
                      <span className="block text-sm font-semibold text-[#0A1748]">{m.entity_name}</span>
                      <span className="block text-xs text-[#5B6478]">{m.email}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          {fieldError('client_user_id')}
        </div>

        {packages.some((p) => !p.is_addon) && (
          <div className="grid grid-cols-2 gap-2" role="group" aria-label="How to describe the project">
            {[['package', 'Choose a package'], ['custom', 'Something else']].map(([value, label]) => (
              <button key={value} type="button" aria-pressed={mode === value} onClick={() => { setMode(value); setErrors({}); }}
                className={`p-3 rounded-lg border-2 text-sm font-semibold ${mode === value ? 'border-[#00AEEF] bg-[#00AEEF]/5 text-[#0A1748]' : 'border-[rgba(10,23,72,0.12)] text-[#5B6478]'}`}>{label}</button>
            ))}
          </div>
        )}
        {byPackage && packages.length > 0 && (
          <div>
            <PackagePicker packages={packages} value={order} showTalent idPrefix="pp" onChange={(next) => { setOrder(next); setErrors((errs) => ({ ...errs, packages: undefined })); }} />
            {fieldError('packages')}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="field-label" htmlFor="pp-title">Project name {byPackage && <span className="font-normal text-[#5B6478]">(optional)</span>}</label>
            <input id="pp-title" value={form.title} onChange={set('title')} className="input" placeholder="Raya promo videos" autoComplete="off" />
            {fieldError('title')}
          </div>
          {!byPackage && <div>
            <label className="field-label" htmlFor="pp-type">Type of work</label>
            <select id="pp-type" value={form.type} onChange={set('type')} className="input">
              {TYPES.map((t) => <option key={t} value={t}>{campaignTypeLabel(t)}</option>)}
            </select>
            {fieldError('type')}
          </div>}
        </div>

        <div>
          <label className="field-label" htmlFor="pp-description">{byPackage ? <>Anything else <span className="font-normal text-[#5B6478]">(optional)</span></> : 'What they need'}</label>
          <textarea id="pp-description" rows={4} value={form.description} onChange={set('description')} className="input"
            placeholder="Paste the brief from the WhatsApp chat: what, where, when, and anything the students should know." />
          {fieldError('description')}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {needsBudget && <div>
            <label className="field-label" htmlFor="pp-budget">What the client pays (RM)</label>
            <input id="pp-budget" type="number" min="0" step="0.01" value={form.budget} onChange={set('budget')} className="input" placeholder="1500.00" />
            {fieldError('budget')}
          </div>}
          <div>
            <label className="field-label" htmlFor="pp-deadline">Deadline <span className="font-normal text-[#5B6478]">(optional)</span></label>
            <input id="pp-deadline" type="date" value={form.deadline} onChange={set('deadline')} className="input" />
            {fieldError('deadline')}
          </div>
        </div>

        <div className="flex justify-end gap-3 pt-1">
          <button type="button" onClick={close} disabled={busy} className="btn-secondary">Cancel</button>
          <button type="submit" disabled={busy} className="btn-primary">
            {busy ? <><Loader2 size={15} className="animate-spin" /> Posting…</> : <><FolderPlus size={15} /> Post project</>}
          </button>
        </div>
      </form>
    </Modal>
  );
};

export default AdminPostProjectModal;
