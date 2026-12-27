import React, { useCallback, useEffect, useState } from 'react';
import { Loader2, Save } from 'lucide-react';
import api from '../api/client';
import FaqEditor from './FaqEditor';
import { useToast } from '../context/ToastContext';
import { forgetOptions } from '../utils/catalog';
import { formatDate, formatMoney, getErrorMessage } from '../utils/format';

const LISTS = ['list', 'milestones'];
const asText = (setting) => (setting.type === 'faq' ? JSON.stringify(setting.value.map(({ q, a }) => ({ q, a }))) : LISTS.includes(setting.type) ? setting.value.join('\n') : String(setting.value));
const NUMBERS = ['percent', 'whole'];
const INPUT = { email: { type: 'email' }, phone: { type: 'tel' }, account: { inputMode: 'numeric', autoComplete: 'off' } };
const drafts = (settings) => Object.fromEntries(settings.map((s) => [s.key, asText(s)]));

// Settings admins can change without a developer. The API sends the list of them (catalog/site_settings.py),
// so a setting added there appears here by itself.
const AdminSettingsPanel = ({ area = null }) => {
  const { showToast } = useToast();
  const [settings, setSettings] = useState(null);
  const [form, setForm] = useState({});
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(null);
  const [accountAgain, setAccountAgain] = useState('');

  const load = useCallback(async () => {
    try {
      const res = await api.get('/catalog/settings/');
      setSettings(res.data.filter((s) => s.area === area));
      setForm(drafts(res.data));
    } catch (err) {
      setSettings([]);
      showToast(getErrorMessage(err, 'Could not load the settings.'), 'error');
    }
  }, [area, showToast]);
  useEffect(() => { load(); }, [load]);

  if (!settings) return <div className="card p-10 text-center text-sm text-[#5B6478]"><Loader2 size={18} className="animate-spin inline mr-2 text-[#00AEEF]" /> Loading settings…</div>;

  // Each heading saves on its own, so a half-finished edit elsewhere isn't saved with it
  const save = async (group, changed) => {
    setBusy(group);
    setErrors({});
    try {
      const res = await api.patch('/catalog/settings/', {
        ...Object.fromEntries(changed.map((s) => [s.key, s.type === 'faq' ? JSON.parse(form[s.key]) : form[s.key]])),
        ...(changed.some((s) => s.bank) && { confirm_account_number: accountAgain }),
      });
      setSettings(res.data.filter((s) => s.area === area));
      const saved = drafts(res.data);
      setForm((f) => ({ ...f, ...Object.fromEntries(changed.map((s) => [s.key, saved[s.key]])) }));
      forgetOptions();
      if (changed.some((s) => s.bank)) setAccountAgain('');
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
      {area === 'website' && (
        <p className="text-sm text-[#5B6478]">
          Saved words are on the website straight away.{' '}
          <a href="/" target="_blank" rel="noreferrer" className="text-[#00729F] font-semibold underline">Open the home page</a>
        </p>
      )}
      {area === 'emails' && (
        <p className="text-sm text-[#5B6478]">
          New words are used from the next email on. UniPact adds the title, the details (such as the amount) and the button by itself.
          Password, bank and other security emails can&apos;t be changed here.
        </p>
      )}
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
                    <label className="field-label" htmlFor={props.id}>{s.label}{LISTS.includes(s.type) && <span className="font-normal text-[#5B6478]"> (one per line)</span>}</label>
                    {s.type === 'faq' ? (
                      <FaqEditor id={props.id} value={JSON.parse(form[s.key])} onChange={(value) => setForm((f) => ({ ...f, [s.key]: JSON.stringify(value) }))} />
                    ) : LISTS.includes(s.type) || s.type === 'lines' ? <textarea {...props} rows={s.type === 'list' ? 7 : s.max_length > 200 ? 5 : 3} className="input" /> : !NUMBERS.includes(s.type) ? (
                      <input {...props} {...INPUT[s.type]} className="input" />
                    ) : (
                      <div className="flex items-center gap-2">
                        {s.unit === 'RM' && <span className="text-sm font-semibold text-[#5B6478]">RM</span>}
                        <input {...props} type="number" min={s.min} max={s.max} step={s.type === 'whole' ? 1 : 0.01} className="input w-32" />
                        <span className="text-sm text-[#5B6478]">{s.type === 'percent' ? '%' : s.unit === 'RM' ? '' : s.unit || 'days'}</span>
                      </div>
                    )}
                    {errors[s.key] && <p className="text-xs text-red-700 mt-1" role="alert">{errors[s.key]}</p>}
                    {s.hint && <p className="field-hint">{s.hint}</p>}
                    {s.key === 'markup_percent' && Number(form[s.key]) >= 0 && form[s.key] !== '' && (
                      <p className="text-sm font-semibold text-[#0B1E63] mt-1" aria-live="polite">
                        Talent rate {formatMoney(100)} → client pays {formatMoney(100 + Number(form[s.key]))} → UniPact keeps {formatMoney(Number(form[s.key]))}
                      </p>
                    )}
                    <p className="text-xs text-[#5B6478] mt-1">
                      {s.updated_at && <>Last changed {formatDate(s.updated_at)}{s.updated_by && ` by ${s.updated_by}`}. </>}
                      {!isDefault && s.default !== '' && (
                        <button type="button" onClick={() => setForm((f) => ({ ...f, [s.key]: asText({ ...s, value: s.default }) }))} className="text-[#00729F] font-semibold underline">
                          Put back the original
                        </button>
                      )}
                    </p>
                  </div>
                );
              })}
            </div>
            {changed.some((s) => s.bank) && (
              <div className="mt-5 rounded-xl border border-amber-300 bg-amber-50 p-4">
                <p className="text-sm text-[#0A1748]"><strong>Clients will pay into this account.</strong> Check it against your bank app or statement. Every admin is emailed about the change.</p>
                <label className="field-label mt-3" htmlFor="set-account-again">Type the account number again</label>
                <input id="set-account-again" value={accountAgain} onChange={(e) => setAccountAgain(e.target.value)} onPaste={(e) => e.preventDefault()}
                  inputMode="numeric" autoComplete="off" className="input sm:max-w-xs" />
                {errors.confirm_account_number && <p className="text-xs text-red-700 mt-1" role="alert">{errors.confirm_account_number}</p>}
              </div>
            )}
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
