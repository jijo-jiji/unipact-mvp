import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import RegisterBackLink from '../components/RegisterBackLink';
import { Building2, AlertTriangle, ArrowRight, Loader2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { getErrorMessage } from '../utils/format';
import TermsConsent from '../components/TermsConsent';
import { ORG_TYPES } from '../utils/constants';
import { useOptions } from '../utils/catalog';
import { usePageTitle } from '../hooks/usePageTitle';

const PUBLIC_DOMAINS = ['gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com', 'icloud.com'];

const CompanyRegister = () => {
  const navigate = useNavigate();
  const { registerCompany } = useAuth();

  const [formData, setFormData] = useState({ email: '', password: '', companyName: '', registrationNumber: '', university: '' });
  const [orgType, setOrgType] = useState('COMPANY');
  const org = ORG_TYPES[orgType];
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  usePageTitle('Create a client account');
  const { universities } = useOptions();

  const domain = formData.email.split('@')[1]?.toLowerCase();
  const isPublicDomain = PUBLIC_DOMAINS.includes(domain);

  const update = (field) => (e) => setFormData({ ...formData, [field]: e.target.value });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (formData.password.length < 8) {
      setError('Please choose a password with at least 8 characters.');
      return;
    }
    setLoading(true);
    try {
      // Registration signs the company in and updates auth state, so the dashboard route lets them through
      await registerCompany({
        email: formData.email.trim(),
        password: formData.password,
        company_name: formData.companyName.trim(),
        org_type: orgType,
        registration_number: orgType === 'CLUB' ? '' : formData.registrationNumber.trim(),
        university: orgType === 'CLUB' ? formData.university.trim() : '',
        accept_terms: acceptTerms,
      });
      navigate('/company/dashboard', { replace: true });
    } catch (err) {
      setError(getErrorMessage(err, 'Registration failed. Please try again.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F5F7FC] text-[#0A1748] font-body flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-2xl card p-6 sm:p-10 animate-fade-in">
        <RegisterBackLink />

        <div className="flex items-center gap-3 mb-8">
          <div className="w-12 h-12 rounded-xl bg-[#0B1E63] text-[#00AEEF] flex items-center justify-center shadow-sm shrink-0">
            <Building2 size={24} />
          </div>
          <div>
            <h1 className="font-heading font-bold text-2xl tracking-tight">Create a client account</h1>
            <p className="text-sm text-[#5B6478] mt-0.5">Post projects for free and work with verified university students.</p>
          </div>
        </div>

        {error && (
          <div className="alert-error mb-6" role="alert">
            <AlertTriangle size={16} className="shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-5">
          <fieldset>
            <legend className="field-label">I&apos;m signing up for</legend>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2" role="radiogroup">
              {Object.keys(ORG_TYPES).filter((key) => !ORG_TYPES[key].adminOnly).map((key) => (
                <label key={key} className={`flex items-center gap-2 p-3 rounded-lg border cursor-pointer text-sm font-semibold ${orgType === key ? 'border-[#00AEEF] bg-[#00AEEF]/5 text-[#0090C6]' : 'border-[rgba(10,23,72,0.15)] bg-white'}`}>
                  <input type="radio" name="org_type" value={key} checked={orgType === key} onChange={() => setOrgType(key)} className="accent-[#00AEEF]" />
                  {ORG_TYPES[key].choiceLabel}
                </label>
              ))}
            </div>
            {orgType === 'NGO' && (
              <p className="field-hint mt-2">After signing up, upload your ROS registration certificate in Account settings. We verify NGOs once it&apos;s in. NGOs can also post unpaid volunteer projects.</p>
            )}
            {orgType === 'CLUB' && (
              <p className="field-hint mt-2">For a university club or society hiring students. After signing up, upload your project proposal signed by your advisor and deputy dean in Account settings. We verify clubs once it&apos;s in.</p>
            )}
          </fieldset>

          <div>
            <label className="field-label" htmlFor="company-email">Work email</label>
            <input id="company-email" type="email" required autoComplete="email" placeholder="you@company.com" value={formData.email} onChange={update('email')} className="input" />
            {isPublicDomain && orgType !== 'CLUB' && (
              <div className="mt-2 bg-amber-50 border border-amber-200 p-3 rounded-lg flex items-start gap-2.5 text-amber-900 text-sm">
                <AlertTriangle size={15} className="shrink-0 mt-0.5 text-amber-600" />
                <span>Personal email addresses need manual review before you can post projects. Use your company email to get started faster.</span>
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="field-label" htmlFor="company-name">{org.nameLabel}</label>
              <input id="company-name" required autoComplete="organization" placeholder={org.namePlaceholder} value={formData.companyName} onChange={update('companyName')} className="input" />
            </div>
            {orgType === 'CLUB' ? (
              <div>
                <label className="field-label" htmlFor="company-university">University</label>
                <input id="company-university" required list="register-club-universities" value={formData.university} onChange={update('university')} className="input" />
                <datalist id="register-club-universities">{universities.map((u) => <option key={u} value={u} />)}</datalist>
              </div>
            ) : (
              <div>
                <label className="field-label" htmlFor="company-ssm">{org.numberLabel}</label>
                <input id="company-ssm" required placeholder={org.numberPlaceholder} value={formData.registrationNumber} onChange={update('registrationNumber')} className="input font-mono" />
                <p className="field-hint">{org.numberHint}</p>
              </div>
            )}
          </div>

          <div>
            <label className="field-label" htmlFor="company-password">Password</label>
            <input id="company-password" type="password" required minLength={8} autoComplete="new-password" placeholder="At least 8 characters" value={formData.password} onChange={update('password')} className="input" />
          </div>

          <TermsConsent checked={acceptTerms} onChange={setAcceptTerms} />

          <button type="submit" disabled={loading} className="btn-primary w-full py-3">
            {loading ? <><Loader2 size={16} className="animate-spin" /> Creating account…</> : <>Create client account <ArrowRight size={16} /></>}
          </button>
        </form>

        <div className="mt-6 pt-6 border-t border-[rgba(10,23,72,0.08)] text-center text-sm text-[#5B6478]">
          Already have an account?{' '}
          <Link to="/login" className="inline-block py-2 font-semibold text-[#00729F] hover:underline">Sign in</Link>
        </div>
      </div>
    </div>
  );
};

export default CompanyRegister;
