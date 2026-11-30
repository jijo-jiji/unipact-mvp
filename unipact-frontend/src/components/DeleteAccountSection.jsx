import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertCircle, Loader2, Trash2 } from 'lucide-react';
import api from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import PasswordField from './PasswordField';
import { getErrorMessage } from '../utils/format';

// Delete your own account (also required by the App Store for apps with sign-up). The server explains what it
// keeps: records it must hold on to (invoices, approval trails) stay without the person's details.
const DeleteAccountSection = () => {
  const navigate = useNavigate();
  const { logout } = useAuth();
  const { showToast } = useToast();
  const [status, setStatus] = useState(null);
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/users/me/delete/').then((res) => setStatus(res.data)).catch(() => setStatus({ can_delete: true, blockers: [] }));
  }, []);

  const remove = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await api.post('/users/me/delete/', { password });
      await logout();
      showToast('Your account has been deleted.', 'success');
      navigate('/login', { replace: true });
    } catch (err) {
      const data = err?.response?.data;
      setError(data?.password?.[0] || data?.detail || getErrorMessage(err));
    } finally { setBusy(false); }
  };

  return (
    <section id="delete" className="card p-6 sm:p-8 scroll-mt-28 border border-red-200">
      <h2 className="font-heading font-bold text-xl">Delete account</h2>
      <p className="text-sm text-[#5B6478] mt-1 mb-5">
        This removes your name, contact details, bank details, documents and photos, and you can no longer sign in.
        Records UniPact must keep, such as invoices, payouts and approval trails, stay on file without your personal details.
      </p>
      {status && !status.can_delete && (
        <div className="alert-error mb-5" role="alert">
          <AlertCircle size={16} className="shrink-0 mt-0.5" />
          <div><p className="font-semibold">You can't delete your account yet</p><ul className="list-disc pl-5">{status.blockers.map((b) => <li key={b}>{b}</li>)}</ul></div>
        </div>
      )}
      {!open ? (
        <button type="button" className="btn bg-red-600 text-white hover:bg-red-700" disabled={!status?.can_delete} onClick={() => setOpen(true)}>
          <Trash2 size={15} aria-hidden="true" /> Delete my account
        </button>
      ) : (
        <form onSubmit={remove} className="space-y-4 max-w-md">
          {error && <div className="alert-error" role="alert"><AlertCircle size={16} className="shrink-0 mt-0.5" /> <span>{error}</span></div>}
          <PasswordField id="delete-password" label="Your password" value={password} onChange={setPassword} autoComplete="current-password" />
          <div>
            <label className="field-label" htmlFor="delete-confirm">Type DELETE to confirm</label>
            <input id="delete-confirm" className="input" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="off" />
          </div>
          <div className="flex flex-wrap gap-3">
            <button type="submit" className="btn bg-red-600 text-white hover:bg-red-700" disabled={busy || !password || confirm.trim().toUpperCase() !== 'DELETE'}>
              {busy ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} aria-hidden="true" />} Delete my account for good
            </button>
            <button type="button" className="btn-secondary" onClick={() => { setOpen(false); setError(''); }}>Cancel</button>
          </div>
        </form>
      )}
    </section>
  );
};

export default DeleteAccountSection;
