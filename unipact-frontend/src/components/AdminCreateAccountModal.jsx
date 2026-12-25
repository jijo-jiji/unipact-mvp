import React, { useState } from 'react';
import { AlertCircle, Briefcase, CheckCircle2, Copy, FolderPlus, GraduationCap, Loader2, Mail, ShieldCheck, UserPlus } from 'lucide-react';
import api from '../api/client';
import Modal from './Modal';
import { DOMAIN_OPTIONS, ORG_TYPES } from '../utils/constants';
import { useOptions } from '../utils/catalog';
import { getErrorMessage } from '../utils/format';

const TYPES = [
  { role: 'STUDENT', label: 'Student', icon: GraduationCap },
  { role: 'COMPANY', label: 'Client', icon: Briefcase },
  { role: 'ADMIN', label: 'Team', icon: ShieldCheck },
];

const EMPTY = {
  email: '', full_name: '', university: '', major: '', domain_focus: 'SOFTWARE_DEV', skills: '',
  company_name: '', company_details: '', org_type: 'COMPANY', registration_number: '', verified: true,
  contact_name: '', contact_phone: '', address: '', send_invitation: true,
};

const REQUIRED = {
  STUDENT: { full_name: "Enter the student's full name.", email: 'Enter their email address.', university: 'Choose their university.' },
  COMPANY: { company_name: 'Enter their name.', email: 'Enter their email address.' },
  ADMIN: { full_name: 'Enter their name.', email: 'Enter their email address.' },
};

// The first message the server gave for each field, so it can sit under that field
const fieldErrors = (data) => Object.fromEntries(
  Object.entries(data && typeof data === 'object' ? data : {})
    .filter(([, value]) => Array.isArray(value))
    .map(([field, value]) => [field, String(value[0])]),
);

// An admin sets up a student or company account. There's no password: the person is emailed a link to
// choose their own, so the admin never knows it. After each one the form can start again, for setting
// up several people in a row. For a client who'd rather UniPact handled everything (a WhatsApp chat or
// a call), the email can wait: the admin sends it later from the account's details.
const AdminCreateAccountModal = ({ isOpen, initialRole = 'STUDENT', onClose, onCreated, onView, onPostProject }) => {
  const { universities, skills } = useOptions();
  const [role, setRole] = useState(initialRole);
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(null);
  const [copied, setCopied] = useState(false);

  // A team member's set-password link, for sending privately (e.g. on WhatsApp) if the email doesn't arrive
  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(created.invitation_link);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  const set = (field) => (e) => {
    const value = e.target.type === 'checkbox' ? e.target.checked : e.target.value;
    setForm((f) => ({ ...f, [field]: value }));
    setErrors((errs) => ({ ...errs, [field]: undefined }));
  };

  const startAgain = () => {
    setForm((f) => ({ ...EMPTY, verified: f.verified, send_invitation: f.send_invitation }));
    setErrors({});
    setError('');
    setCreated(null);
    setCopied(false);
  };

  const close = () => {
    if (busy) return;
    startAgain();
    onClose();
  };

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    // Everything missing at once (the server stops at the first kind of problem it finds)
    const required = role === 'COMPANY' && form.org_type === 'CLUB'
      ? { ...REQUIRED.COMPANY, university: "Choose the club's university." } : REQUIRED[role];
    const missing = Object.fromEntries(
      Object.entries(required).filter(([field]) => !String(form[field] || '').trim()),
    );
    if (Object.keys(missing).length) return setErrors(missing);
    setBusy(true);
    setErrors({});
    const payload = role === 'ADMIN'
      ? { role, email: form.email.trim(), full_name: form.full_name.trim() }
      : role === 'STUDENT'
      ? {
          role, email: form.email.trim(), verified: form.verified, full_name: form.full_name.trim(),
          university: form.university.trim(), major: form.major.trim(), domain_focus: form.domain_focus,
          skills: form.skills.split(',').map((s) => s.trim()).filter(Boolean),
        }
      : {
          role, email: form.email.trim(), verified: form.verified, company_name: form.company_name.trim(),
          company_details: form.company_details.trim(), org_type: form.org_type,
          registration_number: ['CLUB', 'INDIVIDUAL'].includes(form.org_type) ? '' : form.registration_number.trim(),
          university: form.org_type === 'CLUB' ? form.university.trim() : '',
          contact_name: form.contact_name.trim(), contact_phone: form.contact_phone.trim(), address: form.address.trim(),
          send_invitation: form.send_invitation,
        };
    try {
      const res = await api.post('/users/admin/users/create/', payload);
      setCreated(res.data);
      onCreated?.(res.data);
    } catch (err) {
      const byField = fieldErrors(err.response?.data);
      if (Object.keys(byField).length) setErrors(byField);
      else setError(getErrorMessage(err, 'Could not create this account.'));
    } finally {
      setBusy(false);
    }
  };

  const fieldError = (field) => errors[field] && <p className="text-xs text-red-700 mt-1" role="alert">{errors[field]}</p>;

  return (
    <Modal isOpen={isOpen} onClose={close} dismissible={!busy} maxWidth="max-w-xl" icon={<UserPlus size={20} />}
      title="Create an account" subtitle="For a student or a client (company, NGO or student club) you've already spoken to, or a new UniPact team member.">
      {created ? (
        <div className="text-center py-2">
          <span className="w-14 h-14 rounded-full bg-emerald-50 text-emerald-600 flex items-center justify-center mx-auto mb-4"><CheckCircle2 size={28} /></span>
          <p className="font-heading font-bold text-lg">Account created for {created.name}</p>
          <p className="text-sm text-[#5B6478] mt-1.5">
            {created.invitation_sent === false
              ? <>No email sent yet. When they want to log in, open their account and send the invitation.</>
              : <>We&apos;ve emailed <strong className="text-[#0A1748]">{created.email}</strong> a link to set their password. It works for 7 days.</>}
          </p>
          {created.invitation_link && (
            <div className="mt-4 text-left rounded-lg border border-[rgba(10,23,72,0.12)] bg-[#F5F7FC] p-3 text-sm">
              <p className="text-[#5B6478]">If the email doesn&apos;t arrive, copy their one-time link and send it to them privately, for example on WhatsApp. Anyone with the link can set the password, so send it only to them.</p>
              <button type="button" onClick={copyLink} className="btn-secondary btn-sm mt-2">
                <Copy size={14} /> {copied ? 'Link copied' : 'Copy their link'}
              </button>
            </div>
          )}
          <div className="flex flex-wrap justify-center gap-3 mt-6">
            {created.role === 'COMPANY' && onPostProject ? (
              <>
                <button type="button" onClick={() => { const client = created; startAgain(); onPostProject(client); }} className="btn-primary">
                  <FolderPlus size={15} /> Post their project
                </button>
                <button type="button" onClick={startAgain} className="btn-secondary"><UserPlus size={15} /> Create another</button>
              </>
            ) : (
              <button type="button" onClick={startAgain} className="btn-primary"><UserPlus size={15} /> Create another</button>
            )}
            {created.role !== 'ADMIN' && (
              <button type="button" onClick={() => { const id = created.id; startAgain(); onView?.(id); }} className="btn-secondary">View account</button>
            )}
            <button type="button" onClick={close} className="btn-secondary">Done</button>
          </div>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4" noValidate>
          <div role="group" aria-label="Account type" className="grid grid-cols-3 p-1 rounded-lg bg-[#F5F7FC] border border-[rgba(10,23,72,0.12)]">
            {TYPES.map(({ role: value, label, icon }) => (
              <button
                key={value}
                type="button"
                onClick={() => { setRole(value); setErrors({}); setError(''); }}
                aria-pressed={role === value}
                className={`flex items-center justify-center gap-2 py-2 rounded-md text-sm font-semibold transition-colors ${
                  role === value ? 'bg-[#0A1748] text-white' : 'text-[#5B6478] hover:text-[#0A1748]'
                }`}
              >
                {React.createElement(icon, { size: 15 })} {label}
              </button>
            ))}
          </div>

          {error && <div className="alert-error" role="alert"><AlertCircle size={16} className="shrink-0 mt-0.5" /> <span>{error}</span></div>}

          {role === 'ADMIN' ? (
            <>
              <div>
                <label className="field-label" htmlFor="ca-name">Name</label>
                <input id="ca-name" required value={form.full_name} onChange={set('full_name')} className="input" placeholder="Naqiib" autoComplete="off" />
                {fieldError('full_name')}
              </div>
              <div>
                <label className="field-label" htmlFor="ca-email">Email they&apos;ll log in with</label>
                <input id="ca-email" type="email" required value={form.email} onChange={set('email')} className="input" placeholder="name@unipact.com.my" autoComplete="off" />
                {fieldError('email')}
              </div>
              <p className="flex items-start gap-2 p-3 rounded-lg border border-amber-200 bg-amber-50 text-sm text-amber-900">
                <ShieldCheck size={16} className="shrink-0 mt-0.5" />
                <span>Team members get the full admin hub: every user, payment and payout, plus the Outreach page. Add only people who work for UniPact.</span>
              </p>
            </>
          ) : role === 'STUDENT' ? (
            <>
              <div>
                <label className="field-label" htmlFor="ca-name">Full name</label>
                <input id="ca-name" required value={form.full_name} onChange={set('full_name')} className="input" autoComplete="off" />
                {fieldError('full_name')}
              </div>
              <div>
                <label className="field-label" htmlFor="ca-email">Email</label>
                <input id="ca-email" type="email" required value={form.email} onChange={set('email')} className="input" placeholder="name@siswa.edu.my" autoComplete="off" />
                {fieldError('email')}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="field-label" htmlFor="ca-university">University</label>
                  <input id="ca-university" list="ca-universities" required value={form.university} onChange={set('university')} className="input" autoComplete="off" />
                  <datalist id="ca-universities">{universities.map((u) => <option key={u} value={u} />)}</datalist>
                  {fieldError('university')}
                </div>
                <div>
                  <label className="field-label" htmlFor="ca-major">Course <span className="font-normal text-[#5B6478]">(optional)</span></label>
                  <input id="ca-major" value={form.major} onChange={set('major')} className="input" placeholder="Software Engineering" />
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="field-label" htmlFor="ca-track">Main track</label>
                  <select id="ca-track" value={form.domain_focus} onChange={set('domain_focus')} className="input">
                    {DOMAIN_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                  </select>
                </div>
                <div>
                  <label className="field-label" htmlFor="ca-skills">Skills <span className="font-normal text-[#5B6478]">(optional)</span></label>
                  <input id="ca-skills" value={form.skills} onChange={set('skills')} className="input" placeholder="React, Figma, CapCut" />
                  <p className="field-hint">Separate with commas. Your list: {skills.join(', ')}</p>
                  {fieldError('skills')}
                </div>
              </div>
            </>
          ) : (
            <>
              <div>
                <label className="field-label" htmlFor="ca-org-type">Type of client</label>
                <select id="ca-org-type" value={form.org_type} onChange={set('org_type')} className="input">
                  {Object.entries(ORG_TYPES).map(([value, o]) => <option key={value} value={value}>{o.choiceLabel}</option>)}
                </select>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="field-label" htmlFor="ca-company">{ORG_TYPES[form.org_type].nameLabel}</label>
                  <input id="ca-company" required value={form.company_name} onChange={set('company_name')} className="input" autoComplete="off"
                    placeholder={ORG_TYPES[form.org_type].namePlaceholder} />
                  {fieldError('company_name')}
                </div>
                {form.org_type === 'CLUB' ? (
                  <div>
                    <label className="field-label" htmlFor="ca-club-university">University</label>
                    <input id="ca-club-university" list="ca-club-universities" required value={form.university} onChange={set('university')} className="input" autoComplete="off" />
                    <datalist id="ca-club-universities">{universities.map((u) => <option key={u} value={u} />)}</datalist>
                    {fieldError('university')}
                  </div>
                ) : form.org_type === 'INDIVIDUAL' ? null : (
                  <div>
                    <label className="field-label" htmlFor="ca-number">{ORG_TYPES[form.org_type].numberLabel} <span className="font-normal text-[#5B6478]">(optional)</span></label>
                    <input id="ca-number" value={form.registration_number} onChange={set('registration_number')} className="input font-mono"
                      placeholder={ORG_TYPES[form.org_type].numberPlaceholder} autoComplete="off" />
                    {fieldError('registration_number')}
                  </div>
                )}
              </div>
              <div>
                <label className="field-label" htmlFor="ca-email">Email</label>
                <input id="ca-email" type="email" required value={form.email} onChange={set('email')} className="input" placeholder="name@company.com" autoComplete="off" />
                {fieldError('email')}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="field-label" htmlFor="ca-contact-name">Contact person <span className="font-normal text-[#5B6478]">(optional)</span></label>
                  <input id="ca-contact-name" value={form.contact_name} onChange={set('contact_name')} className="input" placeholder="Encik Hafiz" autoComplete="off" />
                  {fieldError('contact_name')}
                </div>
                <div>
                  <label className="field-label" htmlFor="ca-contact-phone">Phone / WhatsApp <span className="font-normal text-[#5B6478]">(optional)</span></label>
                  <input id="ca-contact-phone" type="tel" value={form.contact_phone} onChange={set('contact_phone')} className="input" placeholder="012-345 6789" autoComplete="off" />
                  {fieldError('contact_phone')}
                </div>
              </div>
              <div>
                <label className="field-label" htmlFor="ca-address">Address <span className="font-normal text-[#5B6478]">(optional, printed on quotations and invoices)</span></label>
                <textarea id="ca-address" rows={2} value={form.address} onChange={set('address')} className="input" autoComplete="off" />
                {fieldError('address')}
              </div>
              <div>
                <label className="field-label" htmlFor="ca-details">Notes <span className="font-normal text-[#5B6478]">(optional)</span></label>
                <textarea id="ca-details" rows={2} value={form.company_details} onChange={set('company_details')} className="input" placeholder="How we met" />
              </div>
            </>
          )}

          {role !== 'ADMIN' && (
          <label className="flex items-start gap-3 p-3 rounded-lg border border-[rgba(10,23,72,0.12)] bg-[#F5F7FC] cursor-pointer text-sm">
            <input type="checkbox" checked={form.verified} onChange={set('verified')} className="mt-0.5 w-5 h-5 shrink-0 accent-[#00AEEF]" />
            <span>
              <span className="font-semibold text-[#0A1748]">Mark as verified</span>
              <span className="block text-[#5B6478]">You&apos;ve already checked who they are, so they skip the verification queue. Untick to review them there first.</span>
            </span>
          </label>
          )}

          {role === 'COMPANY' && (
            <label className="flex items-start gap-3 p-3 rounded-lg border border-[rgba(10,23,72,0.12)] bg-[#F5F7FC] cursor-pointer text-sm">
              <input type="checkbox" checked={form.send_invitation} onChange={set('send_invitation')} className="mt-0.5 w-5 h-5 shrink-0 accent-[#00AEEF]" />
              <span>
                <span className="font-semibold text-[#0A1748]">Email them a login link now</span>
                <span className="block text-[#5B6478]">Untick if UniPact is handling everything for them. You can send it later from their account.</span>
              </span>
            </label>
          )}

          {(role !== 'COMPANY' || form.send_invitation) && (
            <p className="flex items-start gap-2 text-xs text-[#5B6478]">
              <Mail size={14} className="shrink-0 mt-px text-[#00729F]" />
              We&apos;ll email them a link to set their own password and accept the terms. It works for 7 days, and you never see their password.
            </p>
          )}

          <div className="flex justify-end gap-3 pt-1">
            <button type="button" onClick={close} disabled={busy} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={busy} className="btn-primary">
              {busy ? <><Loader2 size={15} className="animate-spin" /> Creating…</> : <><UserPlus size={15} /> Create account</>}
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
};

export default AdminCreateAccountModal;
