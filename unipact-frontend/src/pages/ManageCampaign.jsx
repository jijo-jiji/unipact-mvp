import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useParams, useNavigate, useSearchParams, Link } from 'react-router-dom';
import {
  ArrowLeft, Users, Trophy, Clock, CheckCircle2, Star, FileText, Download, Upload, Sparkles,
  CalendarDays, Loader2, ArrowUpRight, AlertCircle, Info, Lock, RotateCcw, Wallet, Flag, Activity, MessageSquare,
} from 'lucide-react';
import { useToast } from '../context/ToastContext';
import api from '../api/client';
import WorkspaceNav from '../components/WorkspaceNav';
import PaymentModal from '../components/PaymentModal';
import OnlinePaymentModal from '../components/OnlinePaymentModal';
import AgreementModal from '../components/AgreementModal';
import { agreementRequiredBy } from '../utils/agreements';
import { downloadInvoice } from '../utils/invoices';
import ImpactStatementCard from '../components/ImpactStatementCard';
import QuotationCard from '../components/QuotationCard';
import PackageSummary from '../components/PackageSummary';
import { projectPrice } from '../utils/catalog';
import RepeatProjectButton from '../components/RepeatProjectButton';
import ProjectProgress from '../components/ProjectProgress';
import ProjectOverview from '../components/ProjectOverview';
import ProjectPayments from '../components/ProjectPayments';
import ProjectMessages from '../components/ProjectMessages';
import { useProjectMessages } from '../hooks/useProjectMessages';
import ConfirmationModal from '../components/ConfirmationModal';
import Modal from '../components/Modal';
import PageLoader from '../components/PageLoader';
import StatusBadge from '../components/StatusBadge';
import { campaignTypeLabel, formatDate, formatMoney, getErrorMessage } from '../utils/format';
import { latestEvents } from '../utils/projectHistory';
import { clientStats } from '../utils/projectSummary';
import { usePageTitle } from '../hooks/usePageTitle';
import { CARD_CHECKOUT_ENABLED } from '../utils/constants';

// Mirrors the backend: AwardApplicationView (club award) still charges this flat fee.
// The V3 student flow (FinalizeMatchView) now charges the full project fee instead - see finalizeMatch below.
const CLUB_FINDERS_FEE = 100;

// The page's sections, as tabs (the same pattern as the admin hub)
const TABS = [
  { key: 'overview', label: 'Overview', icon: <Activity size={16} /> },
  { key: 'team', label: 'Team', icon: <Users size={16} /> },
  { key: 'work', label: 'Milestones & work', icon: <Flag size={16} /> },
  { key: 'messages', label: 'Messages', icon: <MessageSquare size={16} /> },
  { key: 'payments', label: 'Payments', icon: <Wallet size={16} /> },
  { key: 'brief', label: 'Brief & files', icon: <FileText size={16} /> },
];

const ASSET_TYPES = [
  { value: 'DOCUMENT', label: 'Document / brief' },
  { value: 'BRAND', label: 'Brand asset / logo' },
  { value: 'RAW_VIDEO', label: 'Raw video footage' },
  { value: 'RAW_PHOTO', label: 'Raw photography' },
  { value: 'AUDIO_STEM', label: 'Audio' },
  { value: 'OTHER', label: 'Other' },
];

const ManageCampaign = () => {
  usePageTitle('Manage project');
  const { id } = useParams();
  const navigate = useNavigate();
  const { showToast } = useToast();
  const [campaign, setCampaign] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const [payment, setPayment] = useState(null); // { amount, description, onPaid }
  const [invoiceDue, setInvoiceDue] = useState(null); // amount UniPact will invoice for by bank transfer
  const [issuedInvoice, setIssuedInvoice] = useState(null); // emailed automatically when bank details are configured
  const [downloading, setDownloading] = useState(false);
  const [agreementGate, setAgreementGate] = useState(null); // { agreement, retry }: accept it, then carry on
  const [onlinePayment, setOnlinePayment] = useState(null); // { amount, testMode, partial, online } due by FPX (ToyyibPay)
  const [confirmState, setConfirmState] = useState({ isOpen: false });
  const [review, setReview] = useState({ isOpen: false, rating: 5, comment: '' });
  const [asset, setAsset] = useState({ file: null, title: '', type: 'DOCUMENT' });
  const [uploading, setUploading] = useState(false);
  const [revisionModal, setRevisionModal] = useState({ isOpen: false, milestoneId: null, feedback: '' });
  const [milestoneBusy, setMilestoneBusy] = useState(null);
  // A link in an email (…?tab=messages) opens that section straight away
  const [searchParams] = useSearchParams();
  const [activeTab, setActiveTab] = useState(() => (TABS.some((tab) => tab.key === searchParams.get('tab')) ? searchParams.get('tab') : 'overview'));
  const landedRef = useRef(false); // the opening tab is chosen once, when the project first loads
  // The project's conversation exists once work has started (and never for club sponsorships, which have no team)
  const chatEnabled = ['IN_PROGRESS', 'COMPLETED', 'ARCHIVED'].includes(campaign?.status) && (campaign?.assigned_students || []).length > 0;
  const chat = useProjectMessages(id, { enabled: chatEnabled, active: chatEnabled && activeTab === 'messages' });

  const fetchCampaign = useCallback(async () => {
    try {
      const response = await api.get(`/campaigns/${id}/`);
      setCampaign(response.data);
      // Club proposals, and the button that awards the contract, are in the Team tab. Emails about a new
      // proposal link to this page, so open on that tab while there is a contract waiting to be awarded.
      if (!landedRef.current) {
        landedRef.current = true;
        const waitingToAward = response.data.status === 'OPEN' && (response.data.applications || []).length > 0;
        if (waitingToAward && !searchParams.get('tab')) setActiveTab('team');
      }
    } catch (error) {
      showToast(error.response?.status === 404 ? 'That project could not be found.' : getErrorMessage(error, 'Failed to load the project.'), 'error');
    } finally {
      setLoading(false);
    }
  }, [id, showToast, searchParams]);

  useEffect(() => {
    fetchCampaign();
  }, [fetchCampaign]);

  // ---- V3 match confirmation (managed escrow: full project fee, released to the team per milestone) ----
  const finalizeMatch = async () => {
    setBusy(true);
    try {
      await api.post(`/campaigns/${id}/finalize/`, { mock_pay: false });
      showToast('Match confirmed. Your student team can start work now.', 'success');
      await fetchCampaign();
    } catch (error) {
      if (agreementRequiredBy(error)) {
        setAgreementGate({ agreement: agreementRequiredBy(error), retry: finalizeMatch });
      } else if (error.response?.status === 402 && error.response.data?.payment_method === 'toyyibpay') {
        setOnlinePayment({ amount: error.response.data.project_fee ?? campaign.budget, testMode: Boolean(error.response.data.test_mode) });
      } else if (error.response?.status === 402 && error.response.data?.payment_method === 'bank_transfer') {
        // Bank transfer: the invoice is emailed straight away, or (without bank details set up) by an admin
        if (error.response.data.invoice) setIssuedInvoice(error.response.data.invoice);
        else setInvoiceDue(error.response.data.project_fee ?? campaign.budget);
      } else if (error.response?.status === 402) {
        // The server reports what's still outstanding, so a partially-paid project only asks for the rest
        setPayment({ amount: error.response.data?.project_fee ?? campaign.budget, description: `Project fee · ${campaign.title}`, type: 'PROJECT_FEE', onPaid: finalizeMatch });
      } else {
        showToast(getErrorMessage(error, 'Could not confirm the match.'), 'error');
      }
    } finally {
      setBusy(false);
    }
  };

  const isManualBilling = campaign?.payment_structure === 'MANUAL';

  const handleConfirmMatch = () => {
    setConfirmState({
      isOpen: true,
      title: 'Confirm this student match?',
      message: isManualBilling
        ? 'Confirming locks in the team and starts the project. UniPact will invoice you separately for this project.'
        : CARD_CHECKOUT_ENABLED
          ? `Confirming locks in the team and starts the project. This charges the full project fee of ${formatMoney(campaign.budget)}, held in escrow and released as you approve each milestone. UniPact's service is included.`
          : `The project starts once the full project fee of ${formatMoney(campaign.budget)} is paid into escrow, by FPX online banking or by bank transfer. It is released as you approve each milestone. UniPact's service is included.`,
      confirmText: isManualBilling || !CARD_CHECKOUT_ENABLED ? 'Confirm match' : 'Continue to payment',
      onConfirm: finalizeMatch,
    });
  };

  // ---- Paying the balance on a project that has already started (e.g. a client who pays monthly) ----
  const dueNow = Number(campaign?.escrow?.due_now || 0);
  const balance = campaign?.payment_structure === 'MILESTONE' && dueNow > 0 ? dueNow : Number(campaign?.escrow?.outstanding || 0);
  const balancePayable = Boolean(campaign?.is_match_finalized) && ['IN_PROGRESS', 'COMPLETED'].includes(campaign?.status) && balance > 0;
  const openBalancePayment = () => setOnlinePayment({
    amount: balance,
    partial: true,
    online: Boolean(campaign.escrow?.pay_online),
    testMode: Boolean(campaign.escrow?.pay_online && campaign.escrow?.pay_online_test),
  });

  // ---- Milestones (managed escrow) ----
  const reviewMilestone = async (milestoneId, action, feedback) => {
    setMilestoneBusy(milestoneId);
    try {
      await api.post(`/campaigns/${id}/milestones/${milestoneId}/review/`, { action, feedback });
      showToast(action === 'approve' ? 'Milestone approved. Payout has been queued for the team.' : 'Revision requested.', 'success');
      setRevisionModal({ isOpen: false, milestoneId: null, feedback: '' });
      await fetchCampaign();
    } catch (error) {
      const data = error.response?.data;
      if (error.response?.status === 402 && data?.code === 'escrow_insufficient' && balancePayable) {
        showToast(`This milestone costs ${formatMoney(data.required)}, but only ${formatMoney(data.available)} of your payment is in escrow. Pay towards the balance to approve it.`, 'info');
        openBalancePayment();
      } else {
        showToast(getErrorMessage(error, 'Could not update this milestone.'), 'error');
      }
    } finally {
      setMilestoneBusy(null);
    }
  };

  // Approving releases money that can't be taken back, so it asks first
  const confirmApproveMilestone = (m) => {
    const revisionsLeft = m.max_revisions - m.revisions_used;
    setConfirmState({
      isOpen: true,
      title: `Approve milestone ${m.step_number}?`,
      message: `This approves "${m.title}" and releases ${formatMoney(m.amount)} from escrow to your team. A released payment can't be taken back.${
        revisionsLeft > 0 ? ` If the work isn't right yet, cancel and request a revision instead (${revisionsLeft} of ${m.max_revisions} left).` : ''
      }`,
      confirmText: 'Approve and release',
      onConfirm: () => reviewMilestone(m.id, 'approve'),
    });
  };

  // ---- V2.2.1 club award ----
  const executeAward = async (applicationId, clubName) => {
    try {
      await api.post(`/campaigns/application/${applicationId}/award/`);
      showToast(`Contract awarded to ${clubName}.`, 'success');
      await fetchCampaign();
    } catch (error) {
      if (error.response?.status === 402) {
        setPayment({
          amount: CLUB_FINDERS_FEE,
          description: `Finder's fee · ${campaign.title}`,
          onPaid: () => executeAward(applicationId, clubName),
        });
      } else {
        showToast(getErrorMessage(error, 'Could not award the contract.'), 'error');
      }
    }
  };

  const handleAwardClick = (applicationId, clubName) => {
    setConfirmState({
      isOpen: true,
      title: 'Award this contract?',
      message: `Award the contract to ${clubName}? Other applicants will be marked as not selected. This cannot be undone.`,
      confirmText: 'Award contract',
      onConfirm: () => executeAward(applicationId, clubName),
    });
  };

  // ---- Completion & review ----
  const submitReviewAndComplete = async () => {
    setBusy(true);
    try {
      await api.post(`/campaigns/${id}/complete/`, { rating: review.rating, feedback: review.comment });
      showToast('Project completed and your review has been saved.', 'success');
      setReview((r) => ({ ...r, isOpen: false }));
      await fetchCampaign();
    } catch (error) {
      showToast(getErrorMessage(error, 'Could not complete the project.'), 'error');
    } finally {
      setBusy(false);
    }
  };

  // ---- File vault ----
  const handleUploadAsset = async (e) => {
    e.preventDefault();
    if (!asset.file) return;
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append('file', asset.file);
      formData.append('title', asset.title.trim() || asset.file.name);
      formData.append('asset_type', asset.type);
      await api.post(`/campaigns/${id}/assets/`, formData, { headers: { 'Content-Type': 'multipart/form-data' } });
      showToast('File shared with your project team.', 'success');
      setAsset({ file: null, title: '', type: asset.type });
      e.target.reset();
      await fetchCampaign();
    } catch (error) {
      showToast(getErrorMessage(error, 'Upload failed.'), 'error');
    } finally {
      setUploading(false);
    }
  };

  if (loading) return <PageLoader message="Loading project…" />;

  if (!campaign) {
    return (
      <div className="min-h-screen bg-[#F5F7FC] font-body">
        <WorkspaceNav />
        <div className="max-w-md mx-auto text-center py-24 px-4">
          <AlertCircle size={40} className="mx-auto text-[#5B6478]/50 mb-3" />
          <h1 className="font-heading font-bold text-xl mb-2">Project not found</h1>
          <p className="text-sm text-[#5B6478] mb-6">It may have been removed, or it belongs to another account.</p>
          <button onClick={() => navigate('/company/dashboard')} className="btn-primary">Back to projects</button>
        </div>
      </div>
    );
  }

  const team = campaign.assigned_students_details || [];
  const offerStatus = Object.fromEntries((campaign.match_offers || []).map((o) => [o.student, o.status]));
  const deliverables = campaign.student_deliverables || [];
  const milestones = campaign.milestones || [];
  const assets = campaign.client_assets || [];
  const applications = campaign.applications || [];
  const clubAwaitingReview = applications.some((a) => a.status === 'SUBMITTED');
  const milestonesOutstanding = milestones.length > 0 && milestones.some((m) => m.status !== 'APPROVED');
  const allMilestonesApproved = milestones.length > 0 && !milestonesOutstanding;
  // Work handed in against a milestone is kept on the milestone, not in student_deliverables. It counts as
  // submitted work: it is listed with any other shared files, and approving every milestone is enough to
  // complete the project.
  const milestoneSubmissions = milestones.filter(
    (m) => ['SUBMITTED', 'APPROVED'].includes(m.status) && (m.deliverable_url || m.deliverable_file || m.deliverable_notes),
  );
  const submittedCount = milestoneSubmissions.length + deliverables.length;
  const canComplete = campaign.status === 'IN_PROGRESS' && !milestonesOutstanding
    && (allMilestonesApproved || deliverables.length > 0 || clubAwaitingReview);
  const isCompleted = campaign.status === 'COMPLETED';
  // The invoice sent during this visit, or the open one the API returns when the page loads
  const invoice = issuedInvoice || campaign.invoice || null;
  // Club sponsorships (SRS v2.2.1) have applications and a flat finder's fee instead of a student team and escrow
  const isClubFlow = applications.length > 0 && team.length === 0 && milestones.length === 0;
  const awaitingReview = milestones.filter((m) => m.status === 'SUBMITTED').length;

  // Used by the banners and the overview to send the client to the section they need
  const openTab = (key) => {
    setActiveTab(key);
    requestAnimationFrame(() => document.getElementById('project-tabs')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  };

  const handleDownloadInvoice = async () => {
    setDownloading(true);
    try {
      await downloadInvoice(invoice);
    } catch (error) {
      showToast(getErrorMessage(error, 'Could not download the invoice.'), 'error');
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F5F7FC] text-[#0A1748] font-body flex flex-col">
      <WorkspaceNav />

      <main className="max-w-[1160px] w-full mx-auto px-4 sm:px-8 py-8 space-y-6 flex-1 animate-fade-in">
        <Link to="/company/dashboard" className="back-link">
          <ArrowLeft size={15} /> Back to projects
        </Link>

        {/* Header */}
        <section className="card p-6 sm:p-8 space-y-5">
          <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2 mb-2">
                <span className="badge bg-[#00AEEF]/10 border-transparent text-[#00729F]">{campaignTypeLabel(campaign.type)}</span>
                <StatusBadge status={campaign.status} />
              </div>
              <h1 className="font-heading font-extrabold text-2xl sm:text-3xl tracking-tight">{campaign.title}</h1>
              <p className="text-sm text-[#5B6478] mt-1 flex flex-wrap gap-x-4 gap-y-1">
                <span>{campaign.is_volunteer ? <strong className="text-[#0B1E63]">Volunteer project (unpaid)</strong> : <>Price <strong className="text-[#0B1E63]">{projectPrice(campaign)}</strong></>}</span>
                <span className="inline-flex items-center gap-1"><CalendarDays size={14} /> Due {formatDate(campaign.deadline, 'flexible')}</span>
                <span>Posted {formatDate(campaign.created_at)}</span>
              </p>
            </div>
            <RepeatProjectButton campaign={campaign} onRepeated={(next) => navigate(`/manage-campaign/${next.id}`)} />
          </div>
          <div className="pt-5 border-t border-[rgba(10,23,72,0.08)]">
            <ProjectProgress campaign={campaign} />
          </div>
        </section>

        <PackageSummary campaign={campaign} />
        <QuotationCard campaign={campaign} onChanged={fetchCampaign} onAgreementRequired={(agreement) => setAgreementGate({ agreement, retry: fetchCampaign })} />

        {/* Next step callout */}
        {campaign.status === 'OPEN' && team.length === 0 && (
          <div className="flex items-start gap-3 p-4 rounded-xl bg-white border border-[rgba(10,23,72,0.12)] text-sm">
            <Sparkles size={18} className="text-[#00AEEF] shrink-0 mt-0.5" />
            <span><strong>What happens next:</strong> {(campaign.quotations || []).some((q) => q.status === 'ACCEPTED') || campaign.is_volunteer
              ? 'a UniPact admin reviews verified students and proposes the best match. You\'ll see the team here to confirm.'
              : campaign.package_lines?.length > 0
                ? 'UniPact checks your order and sends you the quotation here. Once you accept it, we propose your student team.'
                : 'UniPact will meet you to agree the scope, then send you a quotation here. Once you accept it, we propose your student team.'}</span>
          </div>
        )}
        {campaign.status === 'MATCHED' && campaign.awaiting_student_acceptance && (
          <div className="flex items-start gap-3 p-5 rounded-xl bg-white border border-[rgba(10,23,72,0.12)] text-sm">
            <Clock size={20} className="text-amber-500 shrink-0 mt-0.5" />
            <div>
              <strong className="block text-base">Waiting for the students to accept</strong>
              <span className="text-[#5B6478]">
                A UniPact admin has picked your team and asked each student to accept. We&apos;ll email you as soon as they do, and you can confirm the match here.
              </span>
            </div>
          </div>
        )}
        {((campaign.status === 'MATCHED' && !campaign.awaiting_student_acceptance) || balancePayable) && invoice && (
          <div className="p-5 rounded-xl bg-white border-2 border-[#00AEEF] shadow-sm">
            <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
              <div className="flex items-start gap-3 text-sm">
                <FileText size={20} className="text-[#00AEEF] shrink-0 mt-0.5" />
                <div>
                  <strong className="block text-base">Invoice {invoice.number} sent to your email</strong>
                  <span className="text-[#5B6478]">
                    Pay {formatMoney(invoice.amount)} by bank transfer by {formatDate(invoice.due_date)}, quoting the invoice number.
                    {campaign.status === 'MATCHED' ? 'Your project starts automatically once we record the payment, and we\'ll email you a receipt.' : 'We\'ll email you a receipt once we record the payment.'}
                  </span>
                </div>
              </div>
              <button
                type="button"
                onClick={handleDownloadInvoice}
                disabled={downloading}
                className="btn-primary self-start shrink-0 whitespace-nowrap"
              >
                {downloading ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />} Download invoice
              </button>
            </div>
            <dl className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2 text-sm bg-[#F5F7FC] rounded-lg p-4">
              {[
                ['Bank', invoice.bank_name],
                ['Account name', invoice.bank_account_name],
                ['Account number', invoice.bank_account_number],
                ['Payment reference', invoice.number],
                ...(invoice.description ? [['For', invoice.description]] : []),
                ...(invoice.po_number ? [['Your PO number', invoice.po_number]] : []),
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between sm:block gap-3">
                  <dt className="text-[#5B6478]">{label}</dt>
                  <dd className="font-semibold break-all">{value}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}
        {campaign.status === 'MATCHED' && !campaign.awaiting_student_acceptance && !invoice && (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-5 rounded-xl bg-white border-2 border-[#00AEEF] shadow-sm">
            <div className="flex items-start gap-3 text-sm">
              <Sparkles size={20} className="text-[#00AEEF] shrink-0 mt-0.5" />
              <div>
                <strong className="block text-base">{invoiceDue ? 'Invoice on its way' : 'Your student team is ready'}</strong>
                <span className="text-[#5B6478]">
                  {invoiceDue
                    ? `UniPact will email you an invoice for ${formatMoney(invoiceDue)} to pay by bank transfer, usually within one business day. Once we've received it, click Confirm match again to start the project.`
                    : 'Every student has accepted. Review them in the Team tab, then confirm to start the project.'}
                </span>
              </div>
            </div>
            <button onClick={handleConfirmMatch} disabled={busy} className="btn-primary self-start sm:self-auto">
              {busy ? <Loader2 size={15} className="animate-spin" /> : <Lock size={15} />} Confirm match
            </button>
          </div>
        )}
        {balancePayable && (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-5 rounded-xl bg-white border-2 border-[#00AEEF] shadow-sm">
            <div className="flex items-start gap-3 text-sm">
              <Wallet size={20} className="text-[#00AEEF] shrink-0 mt-0.5" />
              <div>
                <strong className="block text-base">{formatMoney(balance)} {campaign.payment_structure === 'MILESTONE' && dueNow > 0 ? 'due for the next milestone' : 'still to pay'}</strong>
                <span className="text-[#5B6478]">
                  You&apos;ve paid {formatMoney(campaign.escrow.client_paid)} of the {formatMoney(campaign.budget)} project fee.
                  Your team is paid from what&apos;s in escrow, so a milestone can be approved once enough has been paid in.
                </span>
              </div>
            </div>
            <button onClick={openBalancePayment} className="btn-primary self-start sm:self-auto shrink-0 whitespace-nowrap">
              <Wallet size={15} /> Pay now
            </button>
          </div>
        )}
        {campaign.status === 'IN_PROGRESS' && (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-5 rounded-xl bg-white border border-[rgba(10,23,72,0.12)]">
            <div className="flex items-start gap-3 text-sm">
              <Info size={18} className="text-[#00AEEF] shrink-0 mt-0.5" />
              <span>
                {milestonesOutstanding
                  ? milestones.some((m) => m.status === 'SUBMITTED')
                    ? 'A milestone is waiting for your approval. Once every milestone is approved you can complete the project.'
                    : 'Your team is working on it. Each milestone comes to you for approval when they submit it; once all are approved you can complete the project.'
                  : allMilestonesApproved
                    ? 'Every milestone is approved. Complete the project to close it and rate your team.'
                  : canComplete
                    ? 'Work has been submitted. When you are happy with it, approve and complete the project.'
                    : 'The team is working on it. You can approve the project once they submit their work.'}
              </span>
            </div>
            {awaitingReview > 0 ? (
              <button onClick={() => openTab('work')} className="btn-primary self-start sm:self-auto shrink-0 whitespace-nowrap">
                <Flag size={15} /> Review milestone
              </button>
            ) : (
              <button onClick={() => setReview({ isOpen: true, rating: 5, comment: '' })} disabled={!canComplete || busy} className="btn-primary self-start sm:self-auto shrink-0 whitespace-nowrap">
                <CheckCircle2 size={15} /> Approve & complete
              </button>
            )}
          </div>
        )}

        {isCompleted && (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-5 rounded-xl bg-emerald-50 border border-emerald-200">
            <div className="flex items-start gap-3 text-sm text-emerald-900">
              <CheckCircle2 size={20} className="text-emerald-600 shrink-0 mt-0.5" />
              <span><strong className="block text-base">Project completed</strong>Thanks for working with UniPact talent. The work now appears on the team&apos;s portfolios.</span>
            </div>
            {campaign.report_url && (
              <a href={campaign.report_url} target="_blank" rel="noreferrer" className="btn-secondary self-start sm:self-auto">
                <Download size={15} /> Download report
              </a>
            )}
          </div>
        )}
        {isCompleted && team.length > 0 && <ImpactStatementCard campaign={campaign} />}

        {/* Sections */}
        <div id="project-tabs" role="tablist" className="flex gap-1 sm:gap-4 border-b border-[rgba(10,23,72,0.12)] overflow-x-auto overflow-y-hidden scroll-mt-24">
          {TABS.filter((tab) => !(isClubFlow && tab.key === 'messages')).map(({ key, label, icon }) => (
            <button
              key={key}
              role="tab"
              aria-selected={activeTab === key}
              onClick={() => setActiveTab(key)}
              className={`pb-3 px-2 text-sm font-semibold border-b-2 -mb-px whitespace-nowrap flex items-center gap-2 transition-colors ${
                activeTab === key ? 'border-[#00AEEF] text-[#00729F]' : 'border-transparent text-[#5B6478] hover:text-[#0A1748]'
              }`}
            >
              {icon} {label}
              {key === 'work' && awaitingReview > 0 && <span className="badge bg-amber-50 border-amber-200 text-amber-800 px-1.5 py-0">{awaitingReview}</span>}
              {key === 'messages' && chat.unread > 0 && <span className="badge bg-[#00AEEF] border-transparent text-[#0A1748] px-1.5 py-0">{chat.unread}</span>}
            </button>
          ))}
        </div>

        {activeTab === 'overview' && (
          <ProjectOverview
            campaign={campaign}
            stats={clientStats(campaign, isClubFlow)}
            events={latestEvents(campaign)}
            isClubFlow={isClubFlow}
            noTeamText={isClubFlow ? 'Clubs apply to this project. Review their applications in the Team tab.' : 'No team yet. A UniPact admin is reviewing verified students for this project.'}
            onOpenTab={openTab}
          />
        )}

        {activeTab === 'team' && (
          <div className="space-y-6">
            {/* Team */}
            {team.length > 0 && (
              <section className="card p-6 sm:p-8">
                <h2 className="font-heading text-lg font-bold flex items-center gap-2 mb-4">
                  <Users size={18} className="text-[#00AEEF]" /> Student team ({team.length})
                </h2>
                {campaign.match_notes && (
                  <p className="text-sm bg-[#F5F7FC] border border-[rgba(10,23,72,0.08)] rounded-lg p-3 mb-4">
                    <strong className="text-[#00729F]">Admin&apos;s note:</strong> {campaign.match_notes}
                  </p>
                )}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {team.map((s) => (
                    <Link key={s.id} to={`/student/profile/${s.user_id}`} className="bg-[#F5F7FC] border border-[rgba(10,23,72,0.08)] hover:border-[#00AEEF] rounded-lg p-4 text-sm group">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold group-hover:text-[#00729F]">{s.full_name}</span>
                        {s.rating ? (
                          <span className="text-amber-600 font-semibold inline-flex items-center gap-0.5"><Star size={13} className="fill-amber-400 text-amber-400" /> {s.rating}</span>
                        ) : (
                          <span className="text-xs font-semibold text-[#00729F]">New to UniPact</span>
                        )}
                      </div>
                      {campaign.status === 'MATCHED' && offerStatus[s.id] && (
                        <span className={`inline-flex items-center gap-1 text-xs font-semibold mt-1 ${offerStatus[s.id] === 'ACCEPTED' ? 'text-emerald-700' : 'text-amber-700'}`}>
                          {offerStatus[s.id] === 'ACCEPTED' ? <><CheckCircle2 size={12} /> Accepted</> : <><Clock size={12} /> Waiting to accept</>}
                        </span>
                      )}
                      <div className="text-xs text-[#5B6478] mt-0.5">{[s.university, s.major].filter(Boolean).join(' • ')}</div>
                      {s.skills?.length > 0 && (
                        <div className="flex flex-wrap gap-1 mt-2">
                          {s.skills.map((skill) => (
                            <span key={skill} className="text-[11px] px-2 py-0.5 rounded bg-white border border-[rgba(10,23,72,0.08)]">{skill}</span>
                          ))}
                        </div>
                      )}
                      {s.bio && <p className="text-xs text-[#5B6478] mt-2 line-clamp-4">{s.bio}</p>}
                      <span className="text-xs font-semibold text-[#00729F] inline-flex items-center gap-1 mt-2">View portfolio <ArrowUpRight size={12} /></span>
                    </Link>
                  ))}
                </div>
              </section>
            )}

            {/* Club applications (V2.2.1) */}
            {applications.length > 0 && (
              <section className="card p-6 sm:p-8">
                <h2 className="font-heading text-lg font-bold flex items-center gap-2 mb-4">
                  <Trophy size={18} className="text-[#00AEEF]" /> Club applications ({applications.length})
                </h2>
                <div className="space-y-3">
                  {applications.map((app) => (
                    <div key={app.id} className="bg-[#F5F7FC] border border-[rgba(10,23,72,0.08)] rounded-lg p-4 flex flex-col md:flex-row justify-between gap-4 text-sm">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <Link to={`/club/profile/${app.club_user_id}`} className="font-semibold hover:text-[#00729F]">{app.club_name}</Link>
                          <StatusBadge status={isCompleted && ['AWARDED', 'SUBMITTED'].includes(app.status) ? 'COMPLETED' : app.status} />
                        </div>
                        <p className="text-[#5B6478] mt-1">“{app.message}”</p>
                        <div className="text-xs text-[#5B6478] mt-2 flex items-center gap-1.5"><Clock size={12} /> Applied {formatDate(app.submitted_at)}</div>
                        {app.deliverables?.length > 0 && (
                          <div className="flex flex-wrap gap-3 mt-2">
                            {app.deliverables.map((d) => (
                              <a key={d.id} href={d.file} target="_blank" rel="noreferrer" className="text-[#00729F] font-semibold hover:underline inline-flex items-center gap-1 text-xs">
                                <Download size={12} /> Submission {formatDate(d.uploaded_at)}
                              </a>
                            ))}
                          </div>
                        )}
                      </div>
                      {campaign.status === 'OPEN' && app.status === 'PENDING' && (
                        <button onClick={() => handleAwardClick(app.id, app.club_name)} className="btn-primary btn-sm self-start">
                          <Trophy size={14} /> Award contract
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {team.length === 0 && applications.length === 0 && (
              <section className="card p-10 text-center text-sm text-[#5B6478]">
                <Users className="mx-auto mb-2 text-[#00AEEF]" size={28} />
                No team yet. A UniPact admin is reviewing verified students and will propose the best match here.
              </section>
            )}
          </div>
        )}

        {activeTab === 'work' && (
          <div className="space-y-6">
            {/* Milestones (managed escrow) */}
            {milestones.length > 0 && (
              <section className="card p-6 sm:p-8">
                <div className="flex items-center justify-between gap-3 mb-1">
                  <h2 className="font-heading text-lg font-bold flex items-center gap-2">
                    <Flag size={18} className="text-[#00AEEF]" /> Milestones ({milestones.length})
                  </h2>
                  {campaign.escrow && (
                    <span className="text-xs text-[#5B6478] inline-flex items-center gap-1">
                      <Wallet size={13} /> Escrow available: <strong className="text-[#0B1E63]">{formatMoney(campaign.escrow.available)}</strong>
                    </span>
                  )}
                </div>
                <p className="text-sm text-[#5B6478] mb-4">Funds are held by UniPact and released to the team as each milestone is approved.</p>
                <div className="space-y-3">
                  {milestones.map((m) => (
                    <div key={m.id} className="bg-[#F5F7FC] border border-[rgba(10,23,72,0.08)] rounded-lg p-4 text-sm">
                      <div className="flex flex-wrap justify-between items-start gap-2 mb-1">
                        <div className="font-semibold text-base">{m.step_number}. {m.title}</div>
                        <div className="flex items-center gap-2">
                          <span className="font-heading font-bold text-[#0B1E63]">{formatMoney(m.amount)}</span>
                          <StatusBadge status={m.status} />
                        </div>
                      </div>
                      {m.description && <p className="text-[#5B6478] mb-2">{m.description}</p>}
                      {['PENDING', 'IN_PROGRESS'].includes(m.status) && (
                        <p className="text-xs text-[#5B6478]">
                          {deliverables.length > 0
                            ? 'Your team has shared work below but hasn\'t submitted it against this milestone yet. Once they do, you can approve it here and release the payment.'
                            : 'Waiting for your team to submit this milestone. You\'ll be emailed, and can then approve it here.'}
                        </p>
                      )}
                      {m.status === 'REVISION_REQUESTED' && (
                        <p className="text-xs text-[#5B6478]">You asked for changes. It will come back here for approval when your team resubmits.</p>
                      )}
                      {m.status === 'SUBMITTED' && (
                        <div className="mt-2 mb-3 flex flex-wrap gap-4 text-xs">
                          {m.deliverable_url && <a href={m.deliverable_url} target="_blank" rel="noreferrer" className="text-[#00729F] font-semibold hover:underline inline-flex items-center gap-1">Open submission <ArrowUpRight size={12} /></a>}
                          {m.deliverable_file && <a href={m.deliverable_file} target="_blank" rel="noreferrer" className="text-[#00729F] font-semibold hover:underline inline-flex items-center gap-1"><Download size={12} /> Download file</a>}
                          {m.deliverable_notes && <p className="text-[#5B6478] w-full">{m.deliverable_notes}</p>}
                        </div>
                      )}
                      {m.status === 'SUBMITTED' && (
                        <>
                          <div className="flex flex-wrap gap-2 pt-1">
                            <button onClick={() => confirmApproveMilestone(m)} disabled={milestoneBusy === m.id} className="btn-primary btn-sm">
                              {milestoneBusy === m.id ? <Loader2 size={13} className="animate-spin" /> : <CheckCircle2 size={13} />} Approve & release
                            </button>
                            {m.revisions_used < m.max_revisions && (
                              <button onClick={() => setRevisionModal({ isOpen: true, milestoneId: m.id, feedback: '' })} disabled={milestoneBusy === m.id} className="btn-secondary btn-sm">
                                <RotateCcw size={13} /> Request revision
                              </button>
                            )}
                          </div>
                          {/* Client Service Agreement 4.1-4.3: 2 minor revision rounds; 5 working days to review */}
                          <p className="text-xs text-[#5B6478] mt-2">
                            {m.review_due_at && <>Please review by <strong className="text-[#0A1748]">{formatDate(m.review_due_at)}</strong>. After that it is treated as accepted and its payment is released to the team. </>}
                            {m.revisions_used < m.max_revisions
                              ? `Revision rounds used: ${m.revisions_used} of ${m.max_revisions}.`
                              : `The included revision rounds have been used. Further changes are a new Job Order; contact UniPact if the work still doesn't match the brief.`}
                          </p>
                        </>
                      )}
                      {m.status === 'APPROVED' && m.auto_approved && (
                        <p className="text-xs text-[#5B6478]">Accepted automatically when the 5-working-day review period ended.</p>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Deliverables */}
            {(team.length > 0 || deliverables.length > 0) && (
              <section className="card p-6 sm:p-8">
                <h2 className="font-heading text-lg font-bold mb-4">Submitted work ({submittedCount})</h2>
                {submittedCount === 0 ? (
                  <p className="text-sm text-[#5B6478]">Nothing submitted yet. You&apos;ll see links and files here as soon as the team uploads them.</p>
                ) : (
                  <div className="space-y-3">
                    {milestoneSubmissions.map((m) => (
                      <div key={`milestone-${m.id}`} className="bg-[#F5F7FC] border border-[rgba(10,23,72,0.08)] rounded-lg p-4 text-sm">
                        <div className="flex flex-wrap justify-between items-start gap-2 mb-1">
                          <div className="font-semibold text-base">Milestone {m.step_number}: {m.title}</div>
                          <span className="text-xs text-[#5B6478]">{formatDate(m.submitted_at, '')}</span>
                        </div>
                        <div className="text-[#5B6478] mb-2">{m.status === 'APPROVED' ? 'Approved' : 'Waiting for your review above'}</div>
                        {m.deliverable_notes && <p className="bg-white p-3 rounded border border-[rgba(10,23,72,0.06)] mb-2">{m.deliverable_notes}</p>}
                        <div className="flex flex-wrap gap-4">
                          {m.deliverable_url && <a href={m.deliverable_url} target="_blank" rel="noreferrer" className="text-[#00729F] font-semibold hover:underline inline-flex items-center gap-1">Open link <ArrowUpRight size={13} /></a>}
                          {m.deliverable_file && <a href={m.deliverable_file} target="_blank" rel="noreferrer" className="text-[#00729F] font-semibold hover:underline inline-flex items-center gap-1"><Download size={13} /> Download file</a>}
                        </div>
                      </div>
                    ))}
                    {deliverables.map((del) => (
                      <div key={del.id} className="bg-[#F5F7FC] border border-[rgba(10,23,72,0.08)] rounded-lg p-4 text-sm">
                        <div className="flex flex-wrap justify-between items-start gap-2 mb-1">
                          <div className="font-semibold text-base">{del.title}</div>
                          <span className="text-xs text-[#5B6478]">{formatDate(del.submitted_at)}</span>
                        </div>
                        <div className="text-[#5B6478] mb-2">{del.student_name}{del.contribution_role && <> · {del.contribution_role}</>}</div>
                        {del.contribution_summary && <p className="bg-white p-3 rounded border border-[rgba(10,23,72,0.06)] mb-2">{del.contribution_summary}</p>}
                        <div className="flex flex-wrap gap-4">
                          {del.external_url && <a href={del.external_url} target="_blank" rel="noreferrer" className="text-[#00729F] font-semibold hover:underline inline-flex items-center gap-1">Open link <ArrowUpRight size={13} /></a>}
                          {del.file && <a href={del.file} target="_blank" rel="noreferrer" className="text-[#00729F] font-semibold hover:underline inline-flex items-center gap-1"><Download size={13} /> Download file</a>}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}

            {milestones.length === 0 && team.length === 0 && deliverables.length === 0 && (
              <section className="card p-10 text-center text-sm text-[#5B6478]">
                <Flag className="mx-auto mb-2 text-[#00AEEF]" size={28} />
                {isClubFlow
                  ? 'Each club\'s submissions are listed with its application in the Team tab.'
                  : 'Nothing here yet. Milestones and submitted work appear once your team is matched.'}
              </section>
            )}
          </div>
        )}

        {activeTab === 'messages' && <ProjectMessages chat={chat} viewer="client" started={chatEnabled} />}

        {activeTab === 'payments' && (
          <ProjectPayments
            campaign={campaign}
            invoice={invoice}
            isClubFlow={isClubFlow}
            balancePayable={balancePayable}
            onPayNow={openBalancePayment}
            onDownloadInvoice={handleDownloadInvoice}
            downloading={downloading}
          />
        )}

        {activeTab === 'brief' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-6">
            {/* Brief */}
            <section className="card p-6 sm:p-8 space-y-4">
              <h2 className="font-heading text-lg font-bold">Project brief</h2>
              <p className="text-sm leading-relaxed whitespace-pre-line">{campaign.description}</p>
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
                {campaign.software_sub_type && <div><dt className="text-[#5B6478]">Project type</dt><dd className="font-semibold">{campaign.software_sub_type}</dd></div>}
                {campaign.campaign_objective && <div><dt className="text-[#5B6478]">Objective</dt><dd className="font-semibold">{campaign.campaign_objective}</dd></div>}
                {campaign.required_skills?.length > 0 && <div><dt className="text-[#5B6478]">Skills</dt><dd className="font-semibold">{campaign.required_skills.join(', ')}</dd></div>}
                {campaign.target_platforms?.length > 0 && <div><dt className="text-[#5B6478]">Platforms</dt><dd className="font-semibold">{campaign.target_platforms.join(', ')}</dd></div>}
                {campaign.project_outcome && <div className="sm:col-span-2"><dt className="text-[#5B6478]">Expected outcome</dt><dd>{campaign.project_outcome}</dd></div>}
              </dl>
              {campaign.requirements?.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold text-[#5B6478] uppercase tracking-wider mb-2">Deliverables</h3>
                  <ul className="space-y-1.5 text-sm">
                    {campaign.requirements.map((r, i) => (
                      <li key={i} className="flex items-start gap-2"><CheckCircle2 size={15} className="text-[#00AEEF] shrink-0 mt-0.5" /> {r}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          </div>

          {/* File vault */}
          <aside className="card p-6 h-fit space-y-4">
            <div>
              <h2 className="font-heading text-lg font-bold">Project files</h2>
              <p className="text-sm text-[#5B6478]">Briefs, brand assets and raw footage shared with your student team.</p>
            </div>
            {assets.length === 0 ? (
              <p className="text-sm text-[#5B6478] italic">No files shared yet.</p>
            ) : (
              <ul className="space-y-2">
                {assets.map((a) => (
                  <li key={a.id}>
                    <a href={a.file} target="_blank" rel="noreferrer" className="flex items-center gap-3 p-3 rounded-lg border border-[rgba(10,23,72,0.08)] bg-[#F5F7FC] hover:border-[#00AEEF] text-sm group">
                      <FileText size={16} className="text-[#00AEEF] shrink-0" />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium">{a.title}</span>
                        <span className="block text-xs text-[#5B6478]">{ASSET_TYPES.find((t) => t.value === a.asset_type)?.label || a.asset_type} · {formatDate(a.uploaded_at)}</span>
                      </span>
                      <Download size={15} className="text-[#5B6478] group-hover:text-[#00729F] shrink-0" />
                    </a>
                  </li>
                ))}
              </ul>
            )}
            {!isCompleted && (
              <form onSubmit={handleUploadAsset} className="space-y-3 pt-4 border-t border-[rgba(10,23,72,0.08)]">
                <div>
                  <label className="field-label" htmlFor="asset-file">Add a file</label>
                  <input id="asset-file" type="file" required onChange={(e) => setAsset({ ...asset, file: e.target.files?.[0] || null })} className="input text-xs file:mr-2 file:rounded file:border-0 file:bg-[#0B1E63] file:text-white file:px-2.5 file:py-1 file:text-xs" />
                </div>
                <div className="grid grid-cols-1 gap-3">
                  <input value={asset.title} onChange={(e) => setAsset({ ...asset, title: e.target.value })} placeholder="Name (optional)" className="input" aria-label="File name" />
                  <select value={asset.type} onChange={(e) => setAsset({ ...asset, type: e.target.value })} className="input" aria-label="File type">
                    {ASSET_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                  </select>
                </div>
                <button type="submit" disabled={!asset.file || uploading} className="btn-secondary w-full">
                  {uploading ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />} Upload file
                </button>
              </form>
            )}
          </aside>
        </div>
        )}
      </main>

      {/* Review modal */}
      <Modal
        isOpen={review.isOpen}
        onClose={() => !busy && setReview((r) => ({ ...r, isOpen: false }))}
        title="Approve & complete project"
        subtitle="Rate the work. Your rating appears on the team's portfolio."
        icon={<Star size={20} />}
        maxWidth="max-w-md"
      >
        <div className="space-y-5">
          <div>
            <span className="field-label">Rating</span>
            <div className="flex gap-1" role="radiogroup" aria-label="Rating">
              {[1, 2, 3, 4, 5].map((value) => (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={review.rating === value}
                  aria-label={`${value} star${value > 1 ? 's' : ''}`}
                  onClick={() => setReview((r) => ({ ...r, rating: value }))}
                  className="p-1 rounded hover:scale-110 transition-transform"
                >
                  <Star size={30} className={value <= review.rating ? 'fill-amber-400 text-amber-400' : 'text-[rgba(10,23,72,0.2)]'} />
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="field-label" htmlFor="review-comment">Feedback (optional)</label>
            <textarea id="review-comment" rows={4} value={review.comment} onChange={(e) => setReview((r) => ({ ...r, comment: e.target.value }))} className="input" placeholder="What went well? Anything they could improve?" />
            {team.length > 0 && <p className="field-hint">This becomes the starting draft of your testimonial on the students&apos; impact ledgers. You can edit it before signing.</p>}
          </div>
          <div className="flex justify-end gap-3 pt-2">
            <button onClick={() => setReview((r) => ({ ...r, isOpen: false }))} disabled={busy} className="btn-secondary">Cancel</button>
            <button onClick={submitReviewAndComplete} disabled={busy} className="btn-primary">
              {busy ? <Loader2 size={15} className="animate-spin" /> : <CheckCircle2 size={15} />} Complete project
            </button>
          </div>
        </div>
      </Modal>

      {/* Milestone revision modal */}
      <Modal
        isOpen={revisionModal.isOpen}
        onClose={() => !milestoneBusy && setRevisionModal({ isOpen: false, milestoneId: null, feedback: '' })}
        title="Request a revision"
        subtitle="Tell the team what needs to change before you approve this milestone."
        icon={<RotateCcw size={20} />}
        maxWidth="max-w-md"
      >
        <div className="space-y-4">
          <textarea
            rows={4}
            value={revisionModal.feedback}
            onChange={(e) => setRevisionModal((r) => ({ ...r, feedback: e.target.value }))}
            className="input"
            placeholder="What needs to change?"
          />
          <div className="flex justify-end gap-3">
            <button onClick={() => setRevisionModal({ isOpen: false, milestoneId: null, feedback: '' })} disabled={!!milestoneBusy} className="btn-secondary">Cancel</button>
            <button onClick={() => reviewMilestone(revisionModal.milestoneId, 'request_revision', revisionModal.feedback)} disabled={!!milestoneBusy} className="btn-primary">
              {milestoneBusy ? <Loader2 size={15} className="animate-spin" /> : <RotateCcw size={15} />} Send back for revision
            </button>
          </div>
        </div>
      </Modal>

      <OnlinePaymentModal
        isOpen={onlinePayment !== null}
        onClose={() => setOnlinePayment(null)}
        campaign={campaign}
        amount={onlinePayment?.amount}
        testMode={onlinePayment?.testMode}
        allowPartial={Boolean(onlinePayment?.partial)}
        onlineAvailable={onlinePayment?.online !== false}
        onAgreementRequired={(agreement) => setAgreementGate({ agreement })}
        onPaid={() => {
          const wasBalance = onlinePayment?.partial;
          setOnlinePayment(null);
          if (wasBalance) fetchCampaign();
          else finalizeMatch();
        }}
        onInvoiceRequested={({ amount, invoice: issued }) => {
          const wasBalance = onlinePayment?.partial;
          setOnlinePayment(null);
          if (issued) {
            setIssuedInvoice(issued);
            if (wasBalance) showToast(`Invoice ${issued.number} is on its way to your email.`, 'success');
          } else if (wasBalance) {
            showToast(`UniPact will email you an invoice for ${formatMoney(amount)}, usually within one business day.`, 'success');
          } else {
            setInvoiceDue(amount);
          }
        }}
      />

      {agreementGate && (
        <AgreementModal
          agreement={agreementGate.agreement}
          onClose={() => setAgreementGate(null)}
          onAccepted={() => {
            const { retry } = agreementGate;
            setAgreementGate(null);
            retry?.();
          }}
        />
      )}

      <PaymentModal
        isOpen={!!payment}
        onClose={() => setPayment(null)}
        amount={payment?.amount}
        description={payment?.description}
        type={payment?.type}
        campaignId={campaign.id}
        onSuccess={() => payment?.onPaid?.()}
      />

      <ConfirmationModal
        isOpen={confirmState.isOpen}
        onClose={() => setConfirmState((s) => ({ ...s, isOpen: false }))}
        onConfirm={confirmState.onConfirm || (() => {})}
        title={confirmState.title}
        message={confirmState.message}
        confirmText={confirmState.confirmText}
      />
    </div>
  );
};

export default ManageCampaign;
