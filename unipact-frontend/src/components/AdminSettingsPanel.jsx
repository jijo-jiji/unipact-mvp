import React, { useCallback, useEffect, useState } from 'react';
import { Loader2, Save } from 'lucide-react';
import api from '../api/client';
import { useToast } from '../context/ToastContext';
import { forgetOptions } from '../utils/catalog';
import { formatDate, formatMoney, getErrorMessage } from '../utils/format';

const asText = (setting) => (setting.type === 'list' ? setting.value.join('\n') : String(setting.value));
const drafts = (settings) => Object.fromEntries(settings.map((s) => [s.key, asText(s)]));

// Settings admins can change without a developer. The API sends the list of them (catalog/site_settings.py),
// so a setting added there appears here by itself.
const AdminSettingsPanel = () => {
  const { showToast } = useToast();
  const [settings, setSettings] = useState(null);
  const [form, setForm] = useState({});
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(null);

  const load = useCallback(async () => {
    try {
      const res = await api.get('/catalog/settings/');
      setSettings(res.data);
      setForm(drafts(res.data));
    } catch (err) {
      setSettings([]);
      showToast(getErrorMessage(err, 'Could not load the settings.'), 'error');
    }
  }, [showToast]);
  useEffect(() => { load(); }, [load]);

  if (!settings) return <div className="card p-10 text-center text-sm text-[#5B6478]"><Loader2 size={18} className="animate-spin inline mr-2 text-[#00AEEF]" /> Loading settings…</div>;

  // Each heading saves on its own, so a half-finished edit elsewhere isn't saved with it
  const save = async (group, changed) => {
    setBusy(group);
    setErrors({});
    try {
      const res = await api.patch('/catalog/settings/', Object.fromEntries(changed.map((s) => [s.key, form[s.key]])));
      setSettings(res.data);
      const saved = drafts(res.data);
      setForm((f) => ({ ...f, ...Object.fromEntries(changed.map((s) => [s.key, saved[s.key]])) }));
      forgetOptions();
      showToast('Settings saved.', 'success');
    } catch (err) {
      const data = err.response?.data;
      if (data && typeof data === 'object') setErrors(Object.fromEntries(Object.entries(data).map(([k, v]) => [k, String([].concat(v)[0])])));
      showToast(getErrorMessage(err, 'Could not save the settings.'), 'error');
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-6">
      {[...new Set(settings.map((s) => s.group))].map((group) => {
        const items = settings.filter((s) => s.group === group);
        const changed = items.filter((s) => form[s.key] !== asText(s));
        return (
          <section key={group} className="card p-5 sm:p-6">
            <h2 className="font-heading font-bold text-lg mb-4">{group}</h2>
            <div className={`grid grid-cols-1 gap-5 ${items.length > 1 ? 'md:grid-cols-2' : ''}`}>
              {items.map((s) => {
                const props = { id: `set-${s.key}`, value: form[s.key], onChange: (e) => setForm((f) => ({ ...f, [s.key]: e.target.value })) };
                const isDefault = form[s.key] === asText({ ...s, value: s.default });
                return (
                  <div key={s.key}>
                    <label className="field-label" htmlFor={props.id}>{s.label}{s.type === 'list' && <span className="font-normal text-[#5B6478]"> (one per line)</span>}</label>
                    {s.type === 'list' ? <textarea {...props} rows={7} className="input" /> : (
                      <div className="flex items-center gap-2">
                        <input {...props} type="number" min={s.min} max={s.max} step={s.type === 'whole' ? 1 : 0.01} className="input w-32" />
                        <span className="text-sm text-[#5B6478]">{s.type === 'percent' ? '%' : 'days'}</span>
                      </div>
                    )}
                    {errors[s.key] && <p className="text-xs text-red-700 mt-1" role="alert">{errors[s.key]}</p>}
                    <p className="field-hint">{s.hint}</p>
                    {s.key === 'markup_percent' && Number(form[s.key]) >= 0 && form[s.key] !== '' && (
                      <p className="text-sm font-semibold text-[#0B1E63] mt-1" aria-live="polite">
                        Talent rate {formatMoney(100)} → client pays {formatMoney(100 + Number(form[s.key]))} → UniPact keeps {formatMoney(Number(form[s.key]))}
                      </p>
                    )}
                    <p className="text-xs text-[#5B6478] mt-1">
                      {s.updated_at && <>Last changed {formatDate(s.updated_at)}{s.updated_by && ` by ${s.updated_by}`}. </>}
                      {!isDefault && (
                        <button type="button" onClick={() => setForm((f) => ({ ...f, [s.key]: asText({ ...s, value: s.default }) }))} className="text-[#00729F] font-semibold underline">
                          Put back the original
                        </button>
                      )}
                    </p>
                  </div>
                );
              })}
            </div>
            <button type="button" onClick={() => save(group, changed)} disabled={changed.length === 0 || Boolean(busy)} className="btn-primary btn-sm mt-5">
              {busy === group ? <Loader2 size={14} className="animate-spin" /> : <Save size={14} />} Save {group.toLowerCase()}
            </button>
          </section>
        );
      })}
    </div>
  );
};

export default AdminSettingsPanel;
