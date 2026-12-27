import React, { useCallback, useEffect, useState } from 'react';
import { ArrowDown, ArrowUp, Eye, EyeOff, Loader2, Package, Pencil, Plus, Trash2 } from 'lucide-react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import { useToast } from '../context/ToastContext';
import { priceLabel, useOptions } from '../utils/catalog';
import { formatMoney, getErrorMessage } from '../utils/format';
import ConfirmationModal from './ConfirmationModal';
import Modal from './Modal';

const UNITS = [['JOB', 'Each (one job)'], ['HOUR', 'Per hour'], ['MONTH', 'Per month'], ['PERCENT', '% of the order (add-ons only)']];
const NEW = {
  name: '', group: '', category: 'DIGITAL_MARKETING', summary: '', is_addon: false, unit: 'JOB', talent_rate: '', talent_rate_max: '',
  client_price: '', markup_percent: '', included: '', excluded: '', client_needs: '', questions: '', delivery: '', revisions: '',
  skills: '', is_active: true, show_to_clients: true,
};
const NUMBERS = ['talent_rate', 'talent_rate_max', 'client_price', 'markup_percent', 'revisions'];

const cents = (n) => Math.round((n + Number.EPSILON) * 100) / 100;

// What the prices typed so far mean, before saving. The API does the same sum (catalog/pricing.py).
const preview = (form, siteMarkup) => {
  if (form.unit === 'PERCENT') return form.talent_rate ? 'Adds this share to both the client’s price and the talent’s pay.' : 'Priced on request.';
  const markup = Number(form.markup_percent === '' ? siteMarkup : form.markup_percent);
  let client; let talent;
  if (form.client_price !== '') {
    client = [Number(form.client_price)];
    talent = [form.talent_rate !== '' ? Number(form.talent_rate) : cents(client[0] / (1 + markup / 100))];
  } else if (form.talent_rate !== '') {
    talent = [Number(form.talent_rate), ...(form.talent_rate_max !== '' ? [Number(form.talent_rate_max)] : [])];
    client = talent.map((rate) => cents(rate * (1 + markup / 100)));
  } else return 'No price yet: clients see “Price on request” and type their budget.';
  const show = (list) => list.map(formatMoney).join(' – ');
  return `Client pays ${show(client)} · talent gets ${show(talent)} · UniPact keeps ${show(client.map((c, i) => cents(c - talent[i])))}`;
};

const PackageForm = ({ pkg, groups, siteMarkup, onClose, onSaved }) => {
  const { showToast } = useToast();
  const { skills } = useOptions();
  const [form, setForm] = useState(() => (pkg
    ? { ...Object.fromEntries(Object.keys(NEW).map((k) => [k, pkg[k] ?? ''])), skills: (pkg.skills || []).join(', ') } : NEW));
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const set = (field) => (e) => {
    const value = e.target.type === 'checkbox' ? e.target.checked : e.target.value;
    setForm((f) => ({ ...f, [field]: value, ...(field === 'is_addon' && !value && f.unit === 'PERCENT' ? { unit: 'JOB' } : {}) }));
    setErrors((errs) => ({ ...errs, [field]: undefined }));
  };

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    const payload = { ...form, skills: form.skills.split(',').map((s) => s.trim()).filter(Boolean) };
    NUMBERS.forEach((field) => { if (payload[field] === '') payload[field] = null; });
    try {
      const res = pkg ? await api.patch(`/catalog/packages/${pkg.id}/`, payload) : await api.post('/catalog/packages/', payload);
      showToast(`${res.data.name} saved.`, 'success');
      onSaved();
    } catch (err) {
      const data = err.response?.data;
      if (data && typeof data === 'object' && Object.values(data).some(Array.isArray)) setErrors(Object.fromEntries(Object.entries(data).map(([k, v]) => [k, String([].concat(v)[0])])));
      showToast(getErrorMessage(err, 'Could not save this package.'), 'error');
    } finally {
      setBusy(false);
    }
  };

  const field = (name, label, props = {}, hint) => {
    const { as: As = 'input', ...rest } = props;
    return (
      <div>
        <label className="field-label" htmlFor={`pkg-${name}`}>{label}</label>
        <As id={`pkg-${name}`} value={form[name]} onChange={set(name)} className="input" {...rest} />
        {errors[name] ? <p className="text-xs text-red-700 mt-1" role="alert">{errors[name]}</p> : hint && <p className="field-hint">{hint}</p>}
      </div>
    );
  };
  const money = { type: 'number', min: 0, step: '0.01' };
  const percent = form.unit === 'PERCENT';

  return (
    <Modal isOpen onClose={onClose} dismissible={!busy} maxWidth="max-w-2xl" icon={<Package size={20} />} title={pkg ? `Edit ${pkg.name}` : 'New package'}
      subtitle="Changes apply to new projects only. Projects and quotations that already exist keep their price.">
      <form onSubmit={submit} className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {field('name', 'Name', { required: true, maxLength: 120 })}
          {field('group', 'Heading it is listed under', { required: true, maxLength: 80, list: 'pkg-groups', placeholder: 'e.g. Events' })}
          <datalist id="pkg-groups">{groups.map((g) => <option key={g} value={g} />)}</datalist>
          <div>
            <label className="field-label" htmlFor="pkg-category">Type of work</label>
            <select id="pkg-category" value={form.category} onChange={set('category')} className="input">
              <option value="DIGITAL_MARKETING">Digital marketing</option>
              <option value="SOFTWARE_DEVELOPMENT">Software development</option>
            </select>
            <p className="field-hint">Only talent with this type of work are shown when matching.</p>
          </div>
          <div>
            <label className="field-label" htmlFor="pkg-unit">Priced</label>
            <select id="pkg-unit" value={form.unit} onChange={set('unit')} className="input">
              {UNITS.filter(([u]) => u !== 'PERCENT' || form.is_addon).map(([u, label]) => <option key={u} value={u}>{label}</option>)}
            </select>
            {errors.unit && <p className="text-xs text-red-700 mt-1" role="alert">{errors.unit}</p>}
          </div>
        </div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_addon} onChange={set('is_addon')} className="w-4 h-4 accent-[#00AEEF]" /> This is an add-on (chosen together with a package)</label>

        <fieldset className="rounded-lg border border-[rgba(10,23,72,0.12)] bg-[#F5F7FC] p-4 space-y-3">
          <legend className="font-semibold text-sm px-1">Price</legend>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {field('talent_rate', percent ? 'Percentage (%)' : 'Talent rate (RM)', money)}
            {field('talent_rate_max', percent ? 'Up to (%, optional)' : 'Up to (RM, optional)', money, 'Only if the price is a range.')}
            {!percent && field('client_price', 'Fixed client price (RM, optional)', money, 'Fill this to set what the client pays yourself.')}
            {!percent && field('markup_percent', 'UniPact’s percentage (optional)', { ...money, placeholder: `${siteMarkup} (from Company settings)` }, 'Only if this package differs from Settings.')}
          </div>
          <p className="text-sm font-semibold text-[#0B1E63]" aria-live="polite">{preview(form, siteMarkup)}</p>
        </fieldset>

        {field('summary', 'Short description', { maxLength: 255 })}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {field('included', 'What’s included (one per line)', { as: 'textarea', rows: 5 })}
          {field('questions', 'Questions to ask on the form (one per line)', { as: 'textarea', rows: 5, placeholder: 'Event date\nVenue address' })}
          {field('client_needs', 'What we need from the client to start', { as: 'textarea', rows: 3, placeholder: 'Event tentative' }, 'One per line. Goes on the quotation.')}
          {field('excluded', 'Not included', { as: 'textarea', rows: 3 }, 'One per line. Leave empty for the usual lines in Company settings.')}
          {field('delivery', 'Delivery', { maxLength: 255, placeholder: 'Ready within 2 working days after the event ends.' })}
          {field('revisions', 'Rounds of revisions', { type: 'number', min: 0, max: 20, step: 1 }, 'Leave empty for the usual number in Company settings.')}
        </div>
        {field('skills', 'Skills the talent needs', { list: 'pkg-skills', placeholder: 'Photography, Video Editing' }, `Separate with commas. Your list: ${skills.join(', ')}`)}
        <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
          <label className="flex items-center gap-2"><input type="checkbox" checked={form.is_active} onChange={set('is_active')} className="w-4 h-4 accent-[#00AEEF]" /> On sale</label>
          <label className="flex items-center gap-2"><input type="checkbox" checked={form.show_to_clients} onChange={set('show_to_clients')} className="w-4 h-4 accent-[#00AEEF]" /> Clients can choose it themselves</label>
        </div>
        <div className="flex justify-end gap-3">
          <button type="button" onClick={onClose} disabled={busy} className="btn-secondary">Cancel</button>
          <button type="submit" disabled={busy} className="btn-primary">{busy && <Loader2 size={15} className="animate-spin" />} Save package</button>
        </div>
      </form>
    </Modal>
  );
};

// Everything UniPact sells and its prices. The project forms and quotations read from here.
const AdminPackagesPanel = () => {
  const { showToast } = useToast();
  const [packages, setPackages] = useState(null);
  const [markup, setMarkup] = useState('40');
  const [editing, setEditing] = useState(null); // null, 'new' or a package
  const [removing, setRemoving] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [list, settings] = await Promise.all([api.get('/catalog/packages/'), api.get('/catalog/settings/')]);
      setPackages(list.data);
      setMarkup(settings.data.find((s) => s.key === 'markup_percent')?.value ?? '40');
    } catch (err) {
      setPackages((p) => p || []);
      showToast(getErrorMessage(err, 'Could not load the packages.'), 'error');
    }
  }, [showToast]);
  useEffect(() => { load(); }, [load]);

  const act = async (work, fallback) => {
    setBusy(true);
    try {
      await work();
      await load();
    } catch (err) {
      showToast(getErrorMessage(err, fallback), 'error');
    } finally {
      setBusy(false);
    }
  };

  if (!packages) return <div className="card p-10 text-center text-sm text-[#5B6478]"><Loader2 size={18} className="animate-spin inline mr-2 text-[#00AEEF]" /> Loading packages…</div>;

  const groups = [...new Set(packages.map((p) => p.group))];
  // Moving swaps a package with its neighbour under the same heading
  const move = (pkg, by) => {
    const siblings = packages.filter((p) => p.group === pkg.group);
    const other = siblings[siblings.indexOf(pkg) + by];
    const ids = packages.map((p) => (p === pkg ? other.id : p === other ? pkg.id : p.id));
    act(() => api.post('/catalog/packages/order/', { ids }), 'Could not change the order.');
  };
  const icon = 'p-2.5 sm:p-2 rounded-md text-[#5B6478] hover:text-[#0A1748] hover:bg-[#F5F7FC] disabled:opacity-30';

  return (
    <div className="space-y-6">
      <div className="card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <p className="text-sm text-[#5B6478]">
          The client’s price is the talent rate plus <strong className="text-[#0A1748]">{Number(markup)}%</strong>. <Link to="/admin/settings" className="text-[#00729F] font-semibold underline">Change the percentage</Link>
        </p>
        <button type="button" onClick={() => setEditing('new')} className="btn-primary btn-sm shrink-0"><Plus size={14} /> New package</button>
      </div>

      {groups.map((group) => (
        <section key={group} className="card p-5 sm:p-6">
          <h2 className="font-heading font-bold text-lg mb-2">{group}</h2>
          <ul className="divide-y divide-[rgba(10,23,72,0.08)]">
            {packages.filter((p) => p.group === group).map((p, i, list) => (
              <li key={p.id} className={`py-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 ${p.is_active ? '' : 'opacity-60'}`}>
                <div className="min-w-0 flex-1 basis-60">
                  <span className="font-semibold">{p.name}</span>{' '}
                  {!p.is_active && <span className="badge bg-slate-50 text-slate-600 border-slate-200">Off sale</span>}
                  {p.is_active && !p.show_to_clients && <span className="badge bg-amber-50 text-amber-800 border-amber-200">Admins only</span>}
                  <span className="block text-sm text-[#5B6478]">
                    Client pays <strong className="text-[#0B1E63]">{priceLabel(p)}</strong>
                    {p.price && p.unit !== 'PERCENT' && <> · talent gets {priceLabel(p, p.price.talent)}</>}
                    {p.markup_percent !== null && <> · own percentage {Number(p.markup_percent)}%</>}
                  </span>
                </div>
                <div className="flex items-center">
                  <button type="button" className={icon} disabled={busy || i === 0} onClick={() => move(p, -1)} aria-label={`Move ${p.name} up`}><ArrowUp size={16} /></button>
                  <button type="button" className={icon} disabled={busy || i === list.length - 1} onClick={() => move(p, 1)} aria-label={`Move ${p.name} down`}><ArrowDown size={16} /></button>
                  <button type="button" className={icon} disabled={busy} title={p.is_active ? 'Take off sale' : 'Put on sale'} aria-label={`${p.is_active ? 'Take off sale' : 'Put on sale'}: ${p.name}`}
                    onClick={() => act(() => api.patch(`/catalog/packages/${p.id}/`, { is_active: !p.is_active }), 'Could not change this package.')}>
                    {p.is_active ? <Eye size={16} /> : <EyeOff size={16} />}
                  </button>
                  <button type="button" className={icon} disabled={busy} onClick={() => setRemoving(p)} aria-label={`Delete ${p.name}`}><Trash2 size={16} /></button>
                  <button type="button" className="btn-secondary btn-sm ml-1" onClick={() => setEditing(p)}><Pencil size={13} /> Edit</button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {packages.length === 0 && <div className="card p-10 text-center text-sm text-[#5B6478]">No packages yet. Add the first one.</div>}

      {editing && (
        <PackageForm pkg={editing === 'new' ? null : editing} groups={groups} siteMarkup={markup} onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); load(); }} />
      )}
      <ConfirmationModal isOpen={Boolean(removing)} onClose={() => setRemoving(null)} title={`Delete ${removing?.name}?`}
        message="It disappears from this list for good. Projects and quotations that used it are not affected. To stop selling it for now, take it off sale instead."
        confirmText="Delete"
        onConfirm={() => { const pkg = removing; setRemoving(null); act(() => api.delete(`/catalog/packages/${pkg.id}/`), 'Could not delete this package.'); }} />
    </div>
  );
};

export default AdminPackagesPanel;
