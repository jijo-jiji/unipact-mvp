import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  ShieldAlert, CheckCircle2, XCircle, Search, Activity, Users, ChevronLeft, ChevronRight, Ban,
  Briefcase, UserCheck, Check, Sparkles, Lock, FileText, Loader2, Inbox, GraduationCap, UserPlus, Send,
  CreditCard, Wallet, Clock, AlertCircle, Flag, X, Award, Eye, MessageSquare, HeartHandshake, BookOpen, Megaphone, FolderPlus,
  Paperclip,
} from 'lucide-react';
import api from '../api/client';
import { useToast } from '../context/ToastContext';
import WorkspaceNav from '../components/WorkspaceNav';
import ConfirmationModal from '../components/ConfirmationModal';
import Modal from '../components/Modal';
import AdminUserModal from '../components/AdminUserModal';
import AdminQuotationPanel from '../components/AdminQuotationPanel';
import AdminCreateAccountModal from '../components/AdminCreateAccountModal';
import AdminPostProjectModal from '../components/AdminPostProjectModal';
import AdminConversations from '../components/AdminConversations';
import AdminImpactPanel from '../components/AdminImpactPanel';
import AdminLearningPanel from '../components/AdminLearningPanel';
import AdminOutreachPanel from '../components/AdminOutreachPanel';
import AdminDocumentsPanel from '../components/AdminDocumentsPanel';
import { downloadReceipt } from '../utils/invoices';
import StatusBadge from '../components/StatusBadge';
import PageLoader from '../components/PageLoader';
import { campaignTypeLabel, domainLabel, formatDate, formatMoney, getErrorMessage } from '../utils/format';
import { usePageTitle } from '../hooks/usePageTitle';

const TABS = [
  { key: 'dashboard', label: 'Overview', icon: <Activity size={16} /> },
  { key: 'entities', label: 'Users', icon: <Users size={16} /> },
  { key: 'matchmaking', label: 'Matchmaking', icon: <Sparkles size={16} /> },
  { key: 'messages', label: 'Messages', icon: <MessageSquare size={16} /> },
  { key: 'outreach', label: 'Outreach', icon: <Megaphone size={16} /> },
  { key: 'documents', label: 'Documents', icon: <FileText size={16} /> },
  { key: 'payouts', label: 'Payouts', icon: <CreditCard size={16} /> },
  { key: 'ledgers', label: 'Impact ledgers', icon: <Award size={16} /> },
  { key: 'impact', label: 'Impact counter', icon: <HeartHandshake size={16} /> },
  { key: 'learning', label: 'Learning', icon: <BookOpen size={16} /> },
];

// The Users tab shows one type of account at a time
const USER_TYPES = [
  { role: 'STUDENT', label: 'Students', icon: GraduationCap, details: 'University · track' },
  { role: 'COMPANY', label: 'Clients', icon: Briefcase, details: 'Type' },
  // The postponed club sponsorship accounts (SRS v2.2.1); clubs hiring students are clients above
  { role: 'CLUB', label: 'Sponsorship clubs', icon: Users, details: 'University · rank' },
];

const LEDGER_CHECKS = [
  ['client_signed', 'Client signed'],
  ['student_submitted', 'Student submitted'],
  ['escrow_released', 'Payout disbursed'],
];


const LOG_COLORS = {
  FINANCIAL: 'text-emerald-700',
  SECURITY: 'text-red-600',
  MARKETPLACE: 'text-[#00729F]',
  GROWTH: 'text-[#0B1E63]',
};

// Which student domains suit each campaign type
const DOMAIN_FIT = {
  SOFTWARE_DEVELOPMENT: ['SOFTWARE_DEV', 'BOTH'],
  DIGITAL_MARKETING: ['MARKETING', 'BOTH'],
};

// How each student answered this project's offer
const OFFER_BADGES = {
  PENDING: { status: 'PENDING', label: 'Offer sent' },
  ACCEPTED: { status: 'ACCEPTED', label: 'Accepted' },
  DECLINED: { status: 'REJECTED', label: 'Declined' },
};

const useDebounced = (value, delay = 400) => {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(t);
  }, [value, delay]);
  return debounced;
};

const AdminDashboard = ({ initialTab = 'dashboard' }) => {
  usePageTitle('Admin hub');
  const { showToast } = useToast();
  const [activeTab, setActiveTab] = useState(initialTab);
  // Outreach tab badge: how many WhatsApp messages the signed-in sender (or everyone) still has to send
  const [outreachSummary, setOutreachSummary] = useState(null);
  const [confirmState, setConfirmState] = useState({ isOpen: false });

  // Overview
  const [reviews, setReviews] = useState([]);
  const [stats, setStats] = useState({ pending_reviews: 0, system_flags: 0, total_users: 0, total_revenue: 0 });
  const [logs, setLogs] = useState([]);
  const [dashboardLoading, setDashboardLoading] = useState(true);
  const [verdictLoading, setVerdictLoading] = useState(null);
  const [detailUserId, setDetailUserId] = useState(null); // the account whose full details are open

  // Users
  const [entities, setEntities] = useState([]);
  const [entityLoading, setEntityLoading] = useState(false);
  const [entityPage, setEntityPage] = useState(1);
  const [pageInfo, setPageInfo] = useState({ next: false, prev: false, count: 0 });
  const [entityFilters, setEntityFilters] = useState({ role: 'STUDENT', rank: '', tier: '', search: '' });
  const [entityCounts, setEntityCounts] = useState({ STUDENT: 0, COMPANY: 0, CLUB: 0 });
  const [createAccountOpen, setCreateAccountOpen] = useState(false);
  // Posting a project for a client: false (closed), or { client } where client may be null (choose one)
  const [postProject, setPostProject] = useState(false);
  const debouncedSearch = useDebounced(entityFilters.search);

  // Matchmaking
  const [campaigns, setCampaigns] = useState([]);
  const [campaignsLoading, setCampaignsLoading] = useState(false);
  const [campaignFilter, setCampaignFilter] = useState('OPEN');
  const [selectedCampaignId, setSelectedCampaignId] = useState(null);
  const [students, setStudents] = useState([]);
  const [studentSearch, setStudentSearch] = useState('');
  const [selectedStudentIds, setSelectedStudentIds] = useState([]);
  const [matchNotes, setMatchNotes] = useState('');
  // Students are matched once the client accepts a quotation; an admin may override for a special case
  const [quotationAccepted, setQuotationAccepted] = useState(true);
  const [matchWithoutQuotation, setMatchWithoutQuotation] = useState(false);
  const onQuotationsLoaded = useCallback((list) => {
    setQuotationAccepted(list.some((q) => q.status === 'ACCEPTED'));
    setMatchWithoutQuotation(false);
  }, []);
  const [matchSubmitting, setMatchSubmitting] = useState(false);
  const [milestoneRows, setMilestoneRows] = useState([{ title: 'Delivery', percentage: 100 }]);
  const [savingMilestonePlan, setSavingMilestonePlan] = useState(false);
  const [billing, setBilling] = useState({ payment_structure: 'UPFRONT', platform_fee_percent: '' });
  const [savingBilling, setSavingBilling] = useState(false);
  const [selectedEscrow, setSelectedEscrow] = useState(null);
  const [clientPayment, setClientPayment] = useState({ amount: '', reference: '', paid_on: '', receipt: null });
  const [recordingClientPayment, setRecordingClientPayment] = useState(false);

  // Payouts state
  const [payoutsData, setPayoutsData] = useState({ total_disbursed: '0.00', total_pending: '0.00', count_ready: 0, payouts: [] });
  const [payoutsLoading, setPayoutsLoading] = useState(false);
  const [payoutFilter, setPayoutFilter] = useState('');
  const [selectedPayout, setSelectedPayout] = useState(null);
  const [transferRef, setTransferRef] = useState('');
  const [payoutNotes, setPayoutNotes] = useState('');
  const [confirmBankChange, setConfirmBankChange] = useState(false);
  const [recordingPayout, setRecordingPayout] = useState(false);

  const fetchPayouts = useCallback(async (statusFilter = '') => {
    setPayoutsLoading(true);
    try {
      const url = statusFilter ? `/payments/admin/payouts/?status=${statusFilter}` : '/payments/admin/payouts/';
      const res = await api.get(url);
      setPayoutsData(res.data);
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not load payouts registry.'), 'error');
    } finally {
      setPayoutsLoading(false);
    }
  }, [showToast]);

  const handleRecordPayout = async (e) => {
    e.preventDefault();
    if (!selectedPayout || !transferRef.trim()) return;
    setRecordingPayout(true);
    try {
      const res = await api.post(`/payments/admin/payouts/${selectedPayout.id}/record/`, {
        transfer_reference: transferRef.trim(),
        notes: payoutNotes.trim(),
        confirm_bank_change: confirmBankChange,
      });
      showToast(res.data.message || 'Payout recorded as disbursed.', 'success');
      setSelectedPayout(null);
      setTransferRef('');
      setPayoutNotes('');
      fetchPayouts(payoutFilter);
    } catch (err) {
      showToast(getErrorMessage(err, 'Failed to record payout disbursement.'), 'error');
    } finally {
      setRecordingPayout(false);
    }
  };

  // Project conversations (the Messages tab). Loaded with the hub so the tab can show what is unread.
  const [conversations, setConversations] = useState([]);
  const [conversationsLoading, setConversationsLoading] = useState(true);

  const fetchConversations = useCallback(async () => {
    try {
      setConversations((await api.get('/campaigns/conversations/')).data);
    } catch {
      // Refreshed every half minute; keep showing the last list we had
    } finally {
      setConversationsLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchConversations();
    const interval = setInterval(() => {
      if (!document.hidden) fetchConversations();
    }, 30000);
    return () => clearInterval(interval);
  }, [fetchConversations]);

  const unreadMessages = conversations.reduce((sum, c) => sum + c.unread, 0);

  useEffect(() => {
    api.get('/outreach/summary/').then((res) => setOutreachSummary(res.data)).catch(() => {});
  }, []);
  // Opened from a bookmark such as /admin/outreach: bring that tab into view on narrow screens
  useEffect(() => {
    if (dashboardLoading || initialTab === 'dashboard') return;
    document.getElementById(`admin-tab-${initialTab}`)?.scrollIntoView({ block: 'nearest', inline: 'center' });
  }, [dashboardLoading, initialTab]);
  const outreachOpen = outreachSummary
    ? (outreachSummary.me
      ? outreachSummary.open[outreachSummary.me] || 0
      : Object.values(outreachSummary.open).reduce((a, b) => a + b, 0))
    : 0;

  const fetchLogs = useCallback(async () => {

    try {
      const res = await api.get('/users/admin/logs/');
      setLogs(res.data);
    } catch {
      // The feed is best-effort; keep showing the last logs we had
    }
  }, []);

  const fetchDashboardData = useCallback(async () => {
    try {
      const [queueRes, statsRes] = await Promise.all([api.get('/users/admin/queue/'), api.get('/users/admin/stats/')]);
      setReviews(queueRes.data);
      setStats(statsRes.data);
      fetchLogs();
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not load admin data.'), 'error');
    } finally {
      setDashboardLoading(false);
    }
  }, [fetchLogs, showToast]);

  useEffect(() => {
    fetchDashboardData();
  }, [fetchDashboardData]);

  // Poll the activity feed only while the overview is visible
  useEffect(() => {
    if (activeTab !== 'dashboard') return undefined;
    const interval = setInterval(fetchLogs, 10000);
    return () => clearInterval(interval);
  }, [activeTab, fetchLogs]);

  useEffect(() => {
    if (activeTab === 'payouts') {
      fetchPayouts(payoutFilter);
    }
  }, [activeTab, payoutFilter, fetchPayouts]);

  // Impact ledgers review queue
  const [ledgers, setLedgers] = useState([]);
  const [ledgersLoading, setLedgersLoading] = useState(false);
  const [ledgerBusy, setLedgerBusy] = useState(null);

  const fetchLedgers = useCallback(async () => {
    setLedgersLoading(true);
    try {
      setLedgers((await api.get('/campaigns/ledgers/admin/')).data);
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not load impact ledgers.'), 'error');
    } finally {
      setLedgersLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    if (activeTab === 'ledgers') fetchLedgers();
  }, [activeTab, fetchLedgers]);

  const setLedgerPublished = async (ledger, publish) => {
    setLedgerBusy(ledger.slug);
    try {
      const res = await api.post(`/campaigns/ledgers/${ledger.slug}/${publish ? 'publish' : 'unpublish'}/`);
      showToast(res.data.message, 'success');
      await fetchLedgers();
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not update the ledger.'), 'error');
    } finally {
      setLedgerBusy(null);
    }
  };


  const fetchEntities = useCallback(async () => {
    setEntityLoading(true);
    try {
      const params = { page: entityPage };
      if (debouncedSearch) params.search = debouncedSearch;
      if (entityFilters.role) params.role = entityFilters.role;
      if (entityFilters.role === 'CLUB' && entityFilters.rank) params.club_profile__rank = entityFilters.rank;
      if (entityFilters.role === 'COMPANY' && entityFilters.tier) params.company_profile__tier = entityFilters.tier;

      const res = await api.get('/users/admin/entities/', { params });
      setEntities(res.data.results || []);
      setPageInfo({ next: !!res.data.next, prev: !!res.data.previous, count: res.data.count || 0 });
      if (res.data.counts) setEntityCounts(res.data.counts);
    } catch (err) {
      if (err.response?.status === 404 && entityPage > 1) {
        setEntityPage(1); // page no longer exists after filtering
      } else {
        showToast(getErrorMessage(err, 'Could not load users.'), 'error');
      }
    } finally {
      setEntityLoading(false);
    }
  }, [entityPage, debouncedSearch, entityFilters.role, entityFilters.rank, entityFilters.tier, showToast]);

  const fetchMatchmakingData = useCallback(async () => {
    setCampaignsLoading(true);
    try {
      const params = campaignFilter !== 'ALL' ? { status: campaignFilter } : {};
      const [campRes, studRes] = await Promise.all([api.get('/campaigns/', { params }), api.get('/users/admin/students/')]);
      setCampaigns(campRes.data.results || campRes.data || []);
      setStudents(studRes.data || []);
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not load matchmaking data.'), 'error');
    } finally {
      setCampaignsLoading(false);
    }
  }, [campaignFilter, showToast]);

  useEffect(() => {
    if (activeTab === 'entities') fetchEntities();
  }, [activeTab, fetchEntities]);

  useEffect(() => {
    if (activeTab === 'matchmaking') fetchMatchmakingData();
  }, [activeTab, fetchMatchmakingData]);

  const updateFilters = (changes) => {
    setEntityFilters((f) => ({ ...f, ...changes }));
    setEntityPage(1);
  };

  const selectedCampaign = campaigns.find((c) => c.id === selectedCampaignId) || null;
  const escrowLoaded = Boolean(selectedCampaign && selectedEscrow?.campaignId === selectedCampaign.id);

  const handleSelectCampaign = (camp) => {
    setSelectedCampaignId(camp.id);
    setSelectedStudentIds(camp.assigned_students || []);
    setMatchNotes(camp.match_notes || '');
    setMilestoneRows(
      camp.milestones?.length
        ? camp.milestones.map((m) => ({ title: m.title, percentage: Number(m.percentage) }))
        : [{ title: 'Delivery', percentage: 100 }]
    );
    setBilling({ payment_structure: camp.payment_structure || 'UPFRONT', platform_fee_percent: camp.platform_fee_percent ?? '' });
    setClientPayment({ amount: '', reference: '', paid_on: '', receipt: null });
    setSelectedEscrow(null);
    loadEscrow(camp.id);
    // Below the lg breakpoint the match panel sits under the project list, so bring it into view
    if (window.matchMedia('(max-width: 1023px)').matches) {
      requestAnimationFrame(() => document.getElementById('match-panel')?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    }
  };

  // Keyed by campaign so a slow response for a previously-selected project is never shown on another
  const loadEscrow = async (campaignId) => {
    try {
      const res = await api.get(`/campaigns/${campaignId}/`);
      setSelectedEscrow({ campaignId, ...res.data.escrow, invoice: res.data.invoice });
    } catch {
      // Escrow is informational here; the record-payment and approval endpoints enforce it server-side
    }
  };

  const saveBilling = async () => {
    setSavingBilling(true);
    try {
      const fee = String(billing.platform_fee_percent).trim();
      const res = await api.patch(`/campaigns/${selectedCampaign.id}/`, {
        payment_structure: billing.payment_structure,
        platform_fee_percent: fee === '' ? null : fee,
      });
      showToast('Billing settings saved.', 'success');
      setCampaigns((prev) => prev.map((c) => (c.id === selectedCampaign.id ? { ...c, ...res.data } : c)));
      setSelectedEscrow({ campaignId: selectedCampaign.id, ...res.data.escrow });
      if (res.data.milestones?.length) {
        setMilestoneRows(res.data.milestones.map((m) => ({ title: m.title, percentage: Number(m.percentage) })));
      }
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not save billing settings.'), 'error');
    } finally {
      setSavingBilling(false);
    }
  };

  const recordClientPayment = async (e) => {
    e.preventDefault();
    setRecordingClientPayment(true);
    try {
      // Sent as a form so the transfer slip can go with it
      const body = new FormData();
      body.append('amount', clientPayment.amount.trim());
      body.append('reference', clientPayment.reference.trim());
      if (clientPayment.paid_on) body.append('paid_on', clientPayment.paid_on);
      if (clientPayment.receipt) body.append('receipt', clientPayment.receipt);
      const res = await api.post(`/payments/admin/campaigns/${selectedCampaign.id}/record-payment/`, body, { headers: { 'Content-Type': 'multipart/form-data' } });
      setClientPayment({ amount: '', reference: '', paid_on: '', receipt: null });
      if (res.data.project_started) {
        // Paid in full against the client's invoice: the project started without them clicking again
        showToast(`${res.data.message} The invoice is paid and the project has started.`, 'success');
        await fetchMatchmakingData();
      } else {
        showToast(res.data.message || 'Client payment recorded.', 'success');
      }
      await loadEscrow(selectedCampaign.id);
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not record the payment.'), 'error');
    } finally {
      setRecordingClientPayment(false);
    }
  };

  // Rounded to the cent so 33.34 + 33.33 + 33.33 reads as exactly 100, not 99.99999999999999
  const milestonePercentTotal = Math.round(milestoneRows.reduce((sum, r) => sum + (Number(r.percentage) || 0), 0) * 100) / 100;

  const updateMilestoneRow = (index, changes) =>
    setMilestoneRows((rows) => rows.map((r, i) => (i === index ? { ...r, ...changes } : r)));
  const addMilestoneRow = () => setMilestoneRows((rows) => [...rows, { title: '', percentage: 0 }]);
  const removeMilestoneRow = (index) => setMilestoneRows((rows) => rows.filter((_, i) => i !== index));

  // The rows on screen are only a draft (a new project starts with "Delivery 100%") until they are sent
  const savedPlan = selectedCampaign?.milestones || [];
  const planReady = milestonePercentTotal === 100 && milestoneRows.every((r) => r.title.trim());
  const planUnsaved = Boolean(selectedCampaign) && !selectedCampaign.is_match_finalized && (
    savedPlan.length !== milestoneRows.length
    || milestoneRows.some((r, i) => r.title.trim() !== savedPlan[i].title || Number(r.percentage) !== Number(savedPlan[i].percentage))
  );

  const postMilestonePlan = async () => {
    const res = await api.post(`/campaigns/${selectedCampaign.id}/milestones/plan/`, {
      milestones: milestoneRows.map((r, i) => ({ title: r.title.trim() || `Milestone ${i + 1}`, percentage: Number(r.percentage) || 0 })),
    });
    setCampaigns((prev) => prev.map((c) => (c.id === selectedCampaign.id ? { ...c, milestones: res.data } : c)));
  };

  const saveMilestonePlan = async () => {
    setSavingMilestonePlan(true);
    try {
      await postMilestonePlan();
      showToast('Milestone plan saved.', 'success');
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not save the milestone plan.'), 'error');
    } finally {
      setSavingMilestonePlan(false);
    }
  };

  const toggleStudent = (studentId) =>
    setSelectedStudentIds((prev) => (prev.includes(studentId) ? prev.filter((i) => i !== studentId) : [...prev, studentId]));

  const visibleStudents = useMemo(() => {
    const fit = DOMAIN_FIT[selectedCampaign?.type] || [];
    const q = studentSearch.trim().toLowerCase();
    return students
      .filter((s) => !q || [s.full_name, s.email, s.university, ...(s.skills || [])].join(' ').toLowerCase().includes(q))
      .map((s) => ({ ...s, isFit: fit.includes(s.domain_focus) }))
      .sort((a, b) => Number(b.verification_status === 'VERIFIED') - Number(a.verification_status === 'VERIFIED') || Number(b.isFit) - Number(a.isFit));
  }, [students, studentSearch, selectedCampaign?.type]);

  const handleAssignMatch = async () => {
    if (planUnsaved && !planReady) {
      showToast('Finish the milestone plan first: every milestone needs a title and the percentages must add up to 100.', 'error');
      return;
    }
    setMatchSubmitting(true);
    try {
      // The plan on screen goes with the match. Without a saved plan the client is asked to confirm a
      // team they can't confirm ("UniPact hasn't set up a milestone plan").
      if (planUnsaved) await postMilestonePlan();
      const res = await api.post(`/campaigns/${selectedCampaign.id}/match/`, {
        student_ids: selectedStudentIds, match_notes: matchNotes, without_quotation: matchWithoutQuotation,
      });
      showToast(res.data?.message || `Offer sent for "${selectedCampaign.title}".`, 'success');
      if (campaignFilter === 'OPEN') setCampaignFilter('MATCHED');
      else await fetchMatchmakingData();
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not assign the match.'), 'error');
    } finally {
      setMatchSubmitting(false);
    }
  };

  const finalizeMatch = async () => {
    setMatchSubmitting(true);
    try {
      await api.post(`/campaigns/${selectedCampaign.id}/finalize/`, {});
      showToast(`"${selectedCampaign.title}" is locked and now in progress.`, 'success');
      await fetchMatchmakingData();
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not finalize the match.'), 'error');
    } finally {
      setMatchSubmitting(false);
    }
  };

  const handleVerdict = async (entity, action) => {
    const key = `${entity.type}-${entity.id}`;
    setVerdictLoading(key);
    try {
      await api.post(`/users/admin/verify/${entity.type}/${entity.id}/`, { action });
      if (action === 'high_risk') {
        setReviews((list) => list.map((r) => (r.type === entity.type && r.id === entity.id ? { ...r, verification_status: 'HIGH_RISK' } : r)));
        setStats((s) => ({ ...s, system_flags: s.system_flags + 1 }));
      } else {
        setReviews((list) => list.filter((r) => !(r.type === entity.type && r.id === entity.id)));
        setStats((s) => ({ ...s, pending_reviews: Math.max(0, s.pending_reviews - 1) }));
      }
      const name = entity.company_name || entity.club_name || entity.full_name;
      showToast(action === 'approve' ? `${name} is now verified.` : action === 'reject' ? `${name} was rejected.` : `${name} was flagged as high risk.`, 'success');
      if (detailUserId) {
        // Decided from the account's details, which also covers accounts that weren't in the queue:
        // re-read the queue and the counts rather than adjusting them by hand
        setDetailUserId(null);
        fetchDashboardData();
      } else {
        fetchLogs();
      }
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not save the decision.'), 'error');
    } finally {
      setVerdictLoading(null);
    }
  };

  const confirmVerdict = (entity, action) => {
    if (action === 'approve') return handleVerdict(entity, action);
    const name = entity.company_name || entity.club_name || entity.full_name;
    setConfirmState({
      isOpen: true,
      isDanger: true,
      title: action === 'reject' ? `Reject ${name}?` : `Flag ${name} as high risk?`,
      message: action === 'reject' ? 'They will not be able to take part in the marketplace.' : 'Their account stays in the queue for manual review.',
      confirmText: action === 'reject' ? 'Reject' : 'Flag account',
      onConfirm: () => handleVerdict(entity, action),
    });
  };

  const handleBlockUser = (ent) => {
    const blocking = ent.status === 'Active';
    setConfirmState({
      isOpen: true,
      isDanger: blocking,
      title: blocking ? `Block ${ent.entity_name}?` : `Unblock ${ent.entity_name}?`,
      message: blocking ? 'They will be signed out and unable to log in until unblocked.' : 'They will be able to sign in again.',
      confirmText: blocking ? 'Block user' : 'Unblock user',
      onConfirm: async () => {
        try {
          const res = await api.post(`/users/admin/users/${ent.id}/block/`);
          setEntities((list) => list.map((e) => (e.id === ent.id ? { ...e, status: res.data.is_active ? 'Active' : 'Blocked' } : e)));
          showToast(res.data.message, 'success');
        } catch (err) {
          showToast(getErrorMessage(err, 'Could not update the user.'), 'error');
        }
      },
    });
  };

  if (dashboardLoading) return <PageLoader message="Loading admin hub…" />;

  const canAssign = selectedCampaign && ['OPEN', 'MATCHED'].includes(selectedCampaign.status);
  // Latest offer per student for the selected project (admins also see declines and their reasons)
  const selectedOffers = Object.fromEntries((selectedCampaign?.match_offers || []).map((o) => [o.student, o]));

  return (
    <div className="min-h-screen bg-[#F5F7FC] text-[#0A1748] font-body">
      <WorkspaceNav />

      <main className="max-w-[1160px] mx-auto px-4 sm:px-8 py-8">
        <div className="mb-6">
          <h1 className="font-heading font-extrabold text-2xl sm:text-3xl">Operations hub</h1>
          <p className="text-sm text-[#5B6478] mt-1">Verify new accounts, manage users and match students to client projects.</p>
        </div>

        <div role="tablist" className="flex gap-1 sm:gap-4 mb-8 border-b border-[rgba(10,23,72,0.12)] overflow-x-auto overflow-y-hidden">
          {TABS.map(({ key, label, icon }) => (
            <button
              key={key}
              id={`admin-tab-${key}`}
              role="tab"
              aria-selected={activeTab === key}
              onClick={() => setActiveTab(key)}
              className={`pb-3 px-2 text-sm font-semibold border-b-2 -mb-px whitespace-nowrap flex items-center gap-2 transition-colors ${
                activeTab === key ? 'border-[#00AEEF] text-[#00729F]' : 'border-transparent text-[#5B6478] hover:text-[#0A1748]'
              }`}
            >
              {icon} {label}
              {key === 'dashboard' && reviews.length > 0 && <span className="badge bg-amber-50 border-amber-200 text-amber-800 px-1.5 py-0">{reviews.length}</span>}
              {key === 'messages' && unreadMessages > 0 && <span className="badge bg-[#00AEEF] border-transparent text-[#0A1748] px-1.5 py-0">{unreadMessages}</span>}
              {key === 'outreach' && outreachOpen > 0 && <span className="badge bg-emerald-50 border-emerald-200 text-emerald-800 px-1.5 py-0">{outreachOpen}</span>}
            </button>
          ))}
        </div>

        {/* OVERVIEW */}
        {activeTab === 'dashboard' && (
          <>
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
              {[
                { label: 'Awaiting review', value: stats.pending_reviews, className: 'text-amber-600' },
                { label: 'High-risk flags', value: stats.system_flags, className: 'text-red-600' },
                { label: 'Total users', value: stats.total_users, className: 'text-[#0B1E63]' },
                { label: 'Revenue collected', value: formatMoney(stats.total_revenue), className: 'text-emerald-600' },
              ].map((stat) => (
                <div key={stat.label} className="card p-5">
                  <div className="text-xs uppercase font-semibold tracking-wider text-[#5B6478] mb-1">{stat.label}</div>
                  <div className={`font-heading text-2xl sm:text-3xl font-extrabold ${stat.className}`}>{stat.value}</div>
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
              <section className="lg:col-span-2">
                <h2 className="font-heading font-bold text-lg flex items-center gap-2 mb-4">
                  <ShieldAlert size={18} className="text-amber-500" /> Verification queue
                </h2>
                <div className="space-y-4">
                  {reviews.map((entity) => {
                    const key = `${entity.type}-${entity.id}`;
                    const doc = entity.ssm_document || entity.verification_document;
                    const busy = verdictLoading === key;
                    return (
                      <div key={key} className="card p-5">
                        <div className="flex flex-wrap justify-between items-start gap-3 mb-4">
                          <div className="min-w-0">
                            <h3 className="font-semibold text-base flex flex-wrap items-center gap-2">
                              <button type="button" onClick={() => setDetailUserId(entity.user_id)} className="text-left hover:text-[#00729F] hover:underline underline-offset-2">
                                {entity.company_name || entity.club_name || entity.full_name}
                              </button>
                              <span className="badge bg-[#F5F7FC] border-[rgba(10,23,72,0.12)] text-[#5B6478]">{entity.type.toLowerCase()}</span>
                            </h3>
                            <div className="text-sm text-[#5B6478] mt-1 break-words">
                              {entity.email}
                              {entity.university && ` · ${entity.university}`}
                              {entity.type === 'STUDENT' && entity.domain_focus && ` · ${domainLabel(entity.domain_focus)}`}
                              {entity.type === 'COMPANY' && entity.org_type === 'CLUB' && ' · Student club'}
                              {entity.type === 'COMPANY' && entity.org_type === 'INDIVIDUAL' && ' · Individual (private client)'}
                              {entity.type === 'COMPANY' && !['CLUB', 'INDIVIDUAL'].includes(entity.org_type) && (entity.registration_number || entity.company_details) && ` · ${entity.org_type === 'NGO' ? 'NGO, ROS' : 'SSM'} ${entity.registration_number || entity.company_details}`}
                              {entity.type === 'COMPANY' && entity.org_type === 'NGO' && !entity.ssm_document && ' · ROS certificate not uploaded yet'}
                              {entity.type === 'COMPANY' && entity.org_type === 'CLUB' && !entity.ssm_document && ' · signed proposal not uploaded yet'}
                            </div>
                          </div>
                          <StatusBadge status={entity.verification_status} />
                        </div>
                        <div className="flex flex-wrap gap-2 pt-4 border-t border-[rgba(10,23,72,0.08)]">
                          <button onClick={() => confirmVerdict(entity, 'approve')} disabled={busy} className="btn btn-sm bg-emerald-600 text-white hover:bg-emerald-700">
                            {busy ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle2 size={14} />} Approve
                          </button>
                          <button type="button" onClick={() => setDetailUserId(entity.user_id)} className="btn-secondary btn-sm">
                            <Eye size={14} /> View details
                          </button>
                          {doc ? (
                            <a href={doc} target="_blank" rel="noreferrer" className="btn-secondary btn-sm"><FileText size={14} /> View document</a>
                          ) : (
                            <span className="btn-secondary btn-sm opacity-50 cursor-not-allowed" title="No document uploaded"><FileText size={14} /> No document</span>
                          )}
                          {entity.type === 'COMPANY' && entity.verification_status !== 'HIGH_RISK' && (
                            <button onClick={() => confirmVerdict(entity, 'high_risk')} disabled={busy} className="btn-secondary btn-sm text-amber-700 hover:text-amber-800 hover:border-amber-300">
                              <ShieldAlert size={14} /> Flag risk
                            </button>
                          )}
                          <button onClick={() => confirmVerdict(entity, 'reject')} disabled={busy} className="btn-danger btn-sm">
                            <XCircle size={14} /> Reject
                          </button>
                        </div>
                      </div>
                    );
                  })}
                  {reviews.length === 0 && (
                    <div className="card p-10 text-center text-sm text-[#5B6478]">
                      <CheckCircle2 className="mx-auto mb-2 text-emerald-500" size={28} />
                      All caught up. No accounts are waiting for review.
                    </div>
                  )}
                </div>
              </section>

              <section className="card p-5 h-[600px] flex flex-col">
                <h2 className="font-heading font-bold text-lg flex items-center gap-2 pb-3 border-b border-[rgba(10,23,72,0.08)]">
                  <Activity size={16} className="text-[#00AEEF]" /> Activity
                  <span className="ml-auto text-[10px] font-semibold uppercase tracking-wider text-emerald-700 inline-flex items-center gap-1">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" /> Live
                  </span>
                </h2>
                <ul className="flex-1 overflow-y-auto space-y-3 pt-3 text-sm">
                  {logs.map((log) => (
                    <li key={log.id} className="border-b border-[rgba(10,23,72,0.06)] pb-2">
                      <div className="flex items-center gap-2 text-xs">
                        <span className={`font-semibold ${LOG_COLORS[log.category] || 'text-[#5B6478]'}`}>{log.category.toLowerCase()}</span>
                        <span className="text-[#5B6478]">{new Date(log.created_at).toLocaleString('en-MY', { dateStyle: 'short', timeStyle: 'short' })}</span>
                      </div>
                      <p className={`mt-0.5 ${log.level === 'CRITICAL' ? 'text-red-700 font-semibold' : 'text-[#0A1748]'}`}>{log.message}</p>
                    </li>
                  ))}
                  {logs.length === 0 && <li className="text-[#5B6478]">No activity yet.</li>}
                </ul>
              </section>
            </div>
          </>
        )}

        {/* USERS */}
        {activeTab === 'entities' && (
          <div className="space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div role="tablist" aria-label="Account types" className="flex gap-1 p-1 rounded-lg bg-white border border-[rgba(10,23,72,0.12)] overflow-x-auto">
                {USER_TYPES.map(({ role, label, icon }) => {
                  const selected = entityFilters.role === role;
                  return (
                    <button
                      key={role}
                      type="button"
                      role="tab"
                      aria-selected={selected}
                      onClick={() => updateFilters({ role, rank: '', tier: '' })}
                      className={`flex items-center gap-2 px-4 py-2 rounded-md text-sm font-semibold whitespace-nowrap transition-colors ${
                        selected ? 'bg-[#0A1748] text-white' : 'text-[#5B6478] hover:text-[#0A1748]'
                      }`}
                    >
                      {React.createElement(icon, { size: 15 })} {label}
                      <span className={`text-xs px-1.5 rounded-full ${selected ? 'bg-white/15' : 'bg-[#F5F7FC]'}`}>{entityCounts[role] ?? 0}</span>
                    </button>
                  );
                })}
              </div>
              <button type="button" onClick={() => setCreateAccountOpen(true)} className="btn-primary self-start sm:self-auto">
                <UserPlus size={16} /> Create account
              </button>
            </div>

            <div className="card p-5 flex flex-wrap gap-4 items-end">
              <div className="flex-1 min-w-[220px]">
                <label className="field-label" htmlFor="entity-search">Search {USER_TYPES.find((t) => t.role === entityFilters.role)?.label.toLowerCase()}</label>
                <div className="relative">
                  <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#5B6478]" />
                  <input id="entity-search" type="search" placeholder="Name or email" className="input pl-9" value={entityFilters.search} onChange={(e) => updateFilters({ search: e.target.value })} />
                </div>
              </div>
              {entityFilters.role === 'CLUB' && (
                <div>
                  <label className="field-label" htmlFor="entity-rank">Club rank</label>
                  <select id="entity-rank" className="input" value={entityFilters.rank} onChange={(e) => updateFilters({ rank: e.target.value })}>
                    <option value="">All ranks</option>
                    {['S', 'A', 'B', 'C'].map((r) => <option key={r} value={r}>{r}-class</option>)}
                  </select>
                </div>
              )}
              {entityFilters.role === 'COMPANY' && (
                <div>
                  <label className="field-label" htmlFor="entity-tier">Plan</label>
                  <select id="entity-tier" className="input" value={entityFilters.tier} onChange={(e) => updateFilters({ tier: e.target.value })}>
                    <option value="">All plans</option>
                    <option value="FREE">Free</option>
                    <option value="PRO">Pro</option>
                  </select>
                </div>
              )}
            </div>

            <div className="card overflow-hidden">
              {/* Phones: one card per user instead of a sideways-scrolling table */}
              <ul className="lg:hidden divide-y divide-[rgba(10,23,72,0.08)]">
                {entityLoading ? (
                  <li className="p-10 text-center text-sm text-[#5B6478]"><Loader2 size={18} className="animate-spin inline mr-2 text-[#00AEEF]" /> Loading users…</li>
                ) : entities.length === 0 ? (
                  <li className="p-10 text-center text-sm text-[#5B6478]">{entityFilters.search ? 'No one matches this search.' : 'No accounts of this type yet.'}</li>
                ) : (
                  entities.map((ent) => (
                    <li key={ent.id} className="p-4 text-sm">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <button type="button" onClick={() => setDetailUserId(ent.id)} className="font-semibold break-words text-left hover:text-[#00729F] hover:underline underline-offset-2">{ent.entity_name}</button>
                          <div className="text-[#5B6478] break-all">{ent.email}</div>
                        </div>
                      </div>
                      {ent.details && ent.details !== '-' && <div className="text-xs text-[#5B6478] mt-1.5">{ent.details}</div>}
                      <div className="flex items-center justify-between gap-3 mt-3">
                        {ent.status !== 'Active'
                          ? <span className="inline-flex items-center gap-1 text-red-600"><Ban size={14} /> Blocked</span>
                          : ent.invited
                            ? <span className="inline-flex items-center gap-1 text-amber-700" title="Created by an admin. They haven't set a password from the email yet."><Send size={14} /> Invited</span>
                            : <span className="inline-flex items-center gap-1 text-emerald-700"><CheckCircle2 size={14} /> Active</span>}
                        <div className="flex gap-2">
                          <button type="button" onClick={() => setDetailUserId(ent.id)} className="btn-secondary btn-sm"><Eye size={13} /> View</button>
                          <button onClick={() => handleBlockUser(ent)} className={ent.status === 'Active' ? 'btn-danger btn-sm' : 'btn-secondary btn-sm'}>
                            {ent.status === 'Active' ? <><Ban size={13} /> Block</> : 'Unblock'}
                          </button>
                        </div>
                      </div>
                    </li>
                  ))
                )}
              </ul>
              <div className="hidden lg:block overflow-x-auto">
                <table className="w-full text-left text-sm min-w-[720px]">
                  <thead className="bg-[#F5F7FC] text-[#5B6478] text-xs uppercase tracking-wider whitespace-nowrap">
                    <tr>
                      <th className="px-4 py-3 font-semibold">Name</th>
                      <th className="px-4 py-3 font-semibold">Email</th>
                      <th className="px-4 py-3 font-semibold">{USER_TYPES.find((t) => t.role === entityFilters.role)?.details}</th>
                      <th className="px-4 py-3 font-semibold">Status</th>
                      <th className="px-4 py-3 font-semibold text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[rgba(10,23,72,0.08)]">
                    {entityLoading ? (
                      <tr><td colSpan="5" className="p-10 text-center text-[#5B6478]"><Loader2 size={18} className="animate-spin inline mr-2 text-[#00AEEF]" /> Loading users…</td></tr>
                    ) : entities.length === 0 ? (
                      <tr><td colSpan="5" className="p-10 text-center text-[#5B6478]">{entityFilters.search ? 'No one matches this search.' : 'No accounts of this type yet.'}</td></tr>
                    ) : (
                      entities.map((ent) => (
                        <tr key={ent.id} className="hover:bg-[#F5F7FC]/60">
                          <td className="px-4 py-3 font-semibold">
                            <button type="button" onClick={() => setDetailUserId(ent.id)} className="text-left hover:text-[#00729F] hover:underline underline-offset-2">{ent.entity_name}</button>
                          </td>
                          <td className="px-4 py-3 text-[#5B6478]">{ent.email}</td>
                          <td className="px-4 py-3 text-[#5B6478]">{ent.details}</td>
                          <td className="px-4 py-3">
                            {ent.status !== 'Active'
                              ? <span className="inline-flex items-center gap-1 text-red-600"><Ban size={14} /> Blocked</span>
                              : ent.invited
                                ? <span className="inline-flex items-center gap-1 text-amber-700" title="Created by an admin. They haven't set a password from the email yet."><Send size={14} /> Invited</span>
                                : <span className="inline-flex items-center gap-1 text-emerald-700"><CheckCircle2 size={14} /> Active</span>}
                          </td>
                          <td className="px-4 py-3 text-right whitespace-nowrap">
                            <button type="button" onClick={() => setDetailUserId(ent.id)} className="btn-secondary btn-sm mr-2"><Eye size={13} /> View</button>
                            <button onClick={() => handleBlockUser(ent)} className={ent.status === 'Active' ? 'btn-danger btn-sm' : 'btn-secondary btn-sm'}>
                              {ent.status === 'Active' ? <><Ban size={13} /> Block</> : 'Unblock'}
                            </button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
              <div className="px-4 py-3 border-t border-[rgba(10,23,72,0.08)] flex justify-between items-center text-sm text-[#5B6478]">
                <span>{pageInfo.count} {pageInfo.count === 1 ? 'account' : 'accounts'} · page {entityPage}</span>
                <div className="flex gap-2">
                  <button onClick={() => setEntityPage((p) => Math.max(1, p - 1))} disabled={!pageInfo.prev} className="btn-secondary btn-sm" aria-label="Previous page"><ChevronLeft size={15} /></button>
                  <button onClick={() => setEntityPage((p) => p + 1)} disabled={!pageInfo.next} className="btn-secondary btn-sm" aria-label="Next page"><ChevronRight size={15} /></button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* MESSAGES */}
        {activeTab === 'messages' && (
          <AdminConversations
            conversations={conversations}
            loading={conversationsLoading}
            onRefresh={fetchConversations}
            // Opening a conversation reads it: clear its count here without waiting for the next refresh
            onOpened={(id) => setConversations((list) => list.map((c) => (c.id === id ? { ...c, unread: 0 } : c)))}
          />
        )}

        {/* MATCHMAKING */}
        {activeTab === 'matchmaking' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            <section className="lg:col-span-5 space-y-3">
              <div className="flex flex-wrap justify-between items-center gap-2">
                <h2 className="font-heading font-bold text-lg flex items-center gap-2"><Briefcase size={17} className="text-[#00AEEF]" /> Client projects</h2>
                <button type="button" onClick={() => setPostProject({ client: null })} className="btn-primary btn-sm">
                  <FolderPlus size={14} /> Post for a client
                </button>
                <div className="flex gap-1" role="group" aria-label="Filter projects">
                  {[['OPEN', 'Needs match'], ['MATCHED', 'Matched'], ['ALL', 'All']].map(([value, label]) => (
                    <button key={value} onClick={() => setCampaignFilter(value)}
                      className={`px-2.5 py-1 rounded-full text-xs font-semibold border transition-colors ${campaignFilter === value ? 'bg-[#0B1E63] text-white border-[#0B1E63]' : 'bg-white text-[#5B6478] border-[rgba(10,23,72,0.15)] hover:text-[#0A1748]'}`}>
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              {campaignsLoading ? (
                <div className="card p-10 text-center text-sm text-[#5B6478]"><Loader2 size={18} className="animate-spin inline mr-2 text-[#00AEEF]" /> Loading projects…</div>
              ) : campaigns.length === 0 ? (
                <div className="card p-10 text-center text-sm text-[#5B6478]"><Inbox className="mx-auto mb-2 opacity-50" /> No projects in this view.</div>
              ) : (
                <div className="space-y-3 max-h-[720px] overflow-y-auto pr-1">
                  {campaigns.map((camp) => {
                    const isSelected = selectedCampaignId === camp.id;
                    return (
                      <button key={camp.id} onClick={() => handleSelectCampaign(camp)} aria-pressed={isSelected}
                        className={`w-full text-left card p-4 transition-all ${isSelected ? 'border-2 border-[#00AEEF] bg-[#00AEEF]/5' : 'hover:border-[#00AEEF]/50'}`}>
                        <div className="flex justify-between items-start gap-2 mb-1">
                          <h3 className="font-semibold">{camp.title}</h3>
                          <StatusBadge status={camp.status} />
                        </div>
                        <div className="text-sm text-[#5B6478]">{camp.company_name} · {camp.is_volunteer ? 'Volunteer (unpaid)' : formatMoney(camp.budget)} · {campaignTypeLabel(camp.type)}</div>
                        {camp.assigned_students_details?.length > 0 && (
                          <div className="mt-2 text-xs text-emerald-700 flex items-center gap-1">
                            <UserCheck size={13} className="shrink-0" /> {camp.assigned_students_details.map((s) => s.full_name).join(', ')}
                          </div>
                        )}
                        {camp.status === 'MATCHED' && camp.awaiting_student_acceptance && (
                          <div className="mt-1 text-xs text-amber-700">
                            {(camp.match_offers || []).filter((o) => o.status === 'ACCEPTED').length} of {(camp.match_offers || []).filter((o) => ['PENDING', 'ACCEPTED'].includes(o.status)).length} accepted · waiting for students
                          </div>
                        )}
                        {(camp.match_offers || []).some((o) => o.status === 'DECLINED') && ['OPEN', 'MATCHED'].includes(camp.status) && (
                          <div className="mt-1 text-xs text-red-700">
                            Declined: {camp.match_offers.filter((o) => o.status === 'DECLINED').map((o) => o.student_name).join(', ')}
                          </div>
                        )}
                      </button>
                    );
                  })}
                </div>
              )}
            </section>

            <section id="match-panel" className="lg:col-span-7 scroll-mt-24">
              {!selectedCampaign ? (
                <div className="card h-full min-h-[400px] p-8 flex flex-col items-center justify-center text-center">
                  <Sparkles size={32} className="mb-3 text-[#00AEEF]/60" />
                  <div className="font-semibold">Select a project</div>
                  <p className="text-sm text-[#5B6478] mt-1 max-w-sm">Pick a client project from the list to review its requirements and choose the students to match.</p>
                </div>
              ) : (
                <div className="card p-6 space-y-6">
                  <div className="pb-4 border-b border-[rgba(10,23,72,0.08)]">
                    <div className="flex justify-between items-start gap-4">
                      <div>
                        <h2 className="font-heading text-xl font-bold">{selectedCampaign.title}</h2>
                        <p className="text-sm text-[#5B6478] mt-1">{selectedCampaign.company_name} · {formatMoney(selectedCampaign.budget)} · due {formatDate(selectedCampaign.deadline, 'flexible')}</p>
                      </div>
                      <StatusBadge status={selectedCampaign.status} />
                    </div>
                    <p className="text-sm mt-3 line-clamp-4">{selectedCampaign.description}</p>
                    <dl className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-4 bg-[#F5F7FC] p-3 rounded-lg text-sm">
                      <div><dt className="text-xs text-[#5B6478]">Category</dt><dd className="font-medium">{campaignTypeLabel(selectedCampaign.type)}{selectedCampaign.software_sub_type ? ` · ${selectedCampaign.software_sub_type}` : ''}</dd></div>
                      <div><dt className="text-xs text-[#5B6478]">Skills / platforms</dt><dd className="font-medium">{(selectedCampaign.required_skills?.length ? selectedCampaign.required_skills : selectedCampaign.target_platforms || []).join(', ') || 'Any'}</dd></div>
                      <div><dt className="text-xs text-[#5B6478]">Deliverables</dt><dd className="font-medium">{selectedCampaign.requirements?.length || 0}</dd></div>
                    </dl>
                  </div>

                  <AdminQuotationPanel key={selectedCampaign.id} campaign={selectedCampaign} onQuotationsLoaded={onQuotationsLoaded} />

                  <div>
                    <div className="flex flex-wrap justify-between items-center gap-2 mb-3">
                      <h3 className="font-semibold flex items-center gap-2"><Users size={15} className="text-[#00AEEF]" /> Student talent ({students.length})</h3>
                      <span className="text-sm text-[#00729F] font-medium">{selectedStudentIds.length} selected</span>
                    </div>
                    <div className="relative mb-3">
                      <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#5B6478]" />
                      <input type="search" value={studentSearch} onChange={(e) => setStudentSearch(e.target.value)} placeholder="Search by name, university or skill" className="input pl-9" aria-label="Search students" />
                    </div>
                    <div className="max-h-[300px] overflow-y-auto space-y-2 pr-1">
                      {visibleStudents.map((stud) => {
                        const isChecked = selectedStudentIds.includes(stud.id);
                        const isVerified = stud.verification_status === 'VERIFIED';
                        return (
                          <label key={stud.id}
                            className={`p-3 rounded-lg border flex items-center justify-between gap-3 transition-colors ${
                              !isVerified ? 'opacity-60 cursor-not-allowed bg-[#F5F7FC] border-[rgba(10,23,72,0.08)]' : isChecked ? 'bg-[#00AEEF]/5 border-[#00AEEF] cursor-pointer' : 'bg-white border-[rgba(10,23,72,0.12)] hover:border-[#00AEEF]/50 cursor-pointer'
                            }`}>
                            <span className="flex items-center gap-3 min-w-0">
                              <input type="checkbox" checked={isChecked} disabled={!isVerified && !isChecked} onChange={() => toggleStudent(stud.id)} className="w-4 h-4 accent-[#00AEEF] shrink-0" />
                              <span className="min-w-0">
                                <span className="block text-sm font-semibold truncate">{stud.full_name}</span>
                                <span className="block text-xs text-[#5B6478] truncate">{stud.university} · {domainLabel(stud.domain_focus)}{stud.skills?.length ? ` · ${stud.skills.slice(0, 3).join(', ')}` : ''}</span>
                                {selectedOffers[stud.id]?.status === 'DECLINED' && selectedOffers[stud.id].decline_reason && (
                                  <span className="block text-xs text-red-700 mt-0.5 whitespace-normal">Declined: “{selectedOffers[stud.id].decline_reason}”</span>
                                )}
                              </span>
                            </span>
                            <span className="flex flex-col items-end gap-1 shrink-0">
                              {OFFER_BADGES[selectedOffers[stud.id]?.status] && <StatusBadge status={OFFER_BADGES[selectedOffers[stud.id].status].status} label={OFFER_BADGES[selectedOffers[stud.id].status].label} />}
                              {isVerified ? <StatusBadge status="VERIFIED" /> : <StatusBadge status="PENDING_VERIFICATION" label="Not verified" />}
                              {stud.isFit && isVerified && <span className="text-[10px] font-semibold text-[#00729F] inline-flex items-center gap-0.5"><Check size={11} /> Good fit</span>}
                            </span>
                          </label>
                        );
                      })}
                      {visibleStudents.length === 0 && <div className="text-center p-4 text-sm text-[#5B6478]">No students found.</div>}
                    </div>
                  </div>

                  {/* Billing & escrow (admin-only levers) */}
                  <div className="pt-4 border-t border-[rgba(10,23,72,0.08)] space-y-3">
                    <div className="flex flex-wrap justify-between items-center gap-2">
                      <h3 className="font-semibold flex items-center gap-2"><Wallet size={15} className="text-[#00AEEF]" /> Billing &amp; escrow</h3>
                      {escrowLoaded && (
                        <span className="text-xs text-[#5B6478]">
                          Collected {formatMoney(selectedEscrow.collected)} · Released {formatMoney(selectedEscrow.released)} ·{' '}
                          <strong className="text-[#0B1E63]">Available {formatMoney(selectedEscrow.available)}</strong>
                        </span>
                      )}
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="field-label" htmlFor="billing-structure">Payment structure</label>
                        <select
                          id="billing-structure"
                          value={billing.payment_structure}
                          onChange={(e) => setBilling((b) => ({ ...b, payment_structure: e.target.value }))}
                          className="input"
                        >
                          <option value="UPFRONT">Upfront - client pays the full fee to confirm</option>
                          <option value="MANUAL">Manual - UniPact invoices and records payments</option>
                        </select>
                      </div>
                      <div>
                        <label className="field-label" htmlFor="billing-fee">UniPact fee (%)</label>
                        <input
                          id="billing-fee"
                          type="number" min="0" max="100" step="0.01"
                          value={billing.platform_fee_percent}
                          onChange={(e) => setBilling((b) => ({ ...b, platform_fee_percent: e.target.value }))}
                          placeholder="Site default"
                          disabled={selectedCampaign.is_match_finalized}
                          className="input"
                        />
                        {selectedCampaign.is_match_finalized && <p className="field-hint">Locked once the match is finalized.</p>}
                      </div>
                    </div>
                    <button type="button" onClick={saveBilling} disabled={savingBilling} className="btn-secondary btn-sm">
                      {savingBilling ? <Loader2 size={13} className="animate-spin" /> : <Check size={13} />} Save billing settings
                    </button>

                    {escrowLoaded && Number(selectedEscrow.outstanding) > 0 && selectedCampaign.status === 'MATCHED' && !selectedCampaign.awaiting_student_acceptance && billing.payment_structure === 'UPFRONT' && (
                      <div className="flex items-start gap-2 p-3 rounded-lg bg-amber-50 border border-amber-200 text-sm text-amber-900">
                        <AlertCircle size={15} className="shrink-0 mt-0.5" />
                        <span>
                          <strong>Waiting for the client&apos;s payment.</strong>{' '}
                          {selectedEscrow.invoice ? (
                            <>
                              {selectedCampaign.company_name} was emailed invoice <strong>{selectedEscrow.invoice.number}</strong> for {formatMoney(selectedEscrow.invoice.amount)},
                              due {formatDate(selectedEscrow.invoice.due_date)}. Look for that number as the transfer reference and record the payment below; the project starts automatically once it is paid in full.
                            </>
                          ) : (
                            <>
                              Invoice {selectedCampaign.company_name} for {formatMoney(selectedEscrow.outstanding)} by bank transfer.
                              Record it below once it reaches UniPact&apos;s account; the client is emailed a receipt and can then confirm the match.
                            </>
                          )}
                        </span>
                      </div>
                    )}

                    {escrowLoaded && Number(selectedEscrow.outstanding) === 0 ? (
                      <p className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-sm text-emerald-800 flex items-center gap-2">
                        <CheckCircle2 size={15} className="shrink-0" /> Project fee paid in full ({formatMoney(selectedEscrow.client_paid)}).
                      </p>
                    ) : (
                    <form onSubmit={recordClientPayment} className="p-3 rounded-lg bg-[#F5F7FC] border border-[rgba(10,23,72,0.08)] space-y-2">
                      <div className="flex flex-wrap justify-between items-baseline gap-2">
                        <p className="text-sm font-medium">Record a client bank transfer</p>
                        {escrowLoaded && (
                          <span className="text-sm">
                            Outstanding <strong className="text-[#0B1E63]">{formatMoney(selectedEscrow.outstanding)}</strong>
                            <button type="button" onClick={() => setClientPayment((p) => ({ ...p, amount: String(selectedEscrow.outstanding) }))} className="ml-2 text-xs font-semibold text-[#00729F] hover:underline">
                              Use full amount
                            </button>
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-[#5B6478]">Only record money that has actually reached UniPact&apos;s bank account - it immediately becomes available to release to students.</p>
                      <div className="flex flex-col sm:flex-row gap-2">
                        <input
                          type="number" min="0" step="0.01"
                          value={clientPayment.amount}
                          onChange={(e) => setClientPayment((p) => ({ ...p, amount: e.target.value }))}
                          placeholder="Amount (RM)"
                          aria-label="Amount received"
                          className="input sm:w-36"
                        />
                        <input
                          value={clientPayment.reference}
                          onChange={(e) => setClientPayment((p) => ({ ...p, reference: e.target.value }))}
                          placeholder="Bank / DuitNow reference"
                          aria-label="Payment reference"
                          className="input flex-1 font-mono"
                        />
                      </div>
                      <div className="flex flex-col sm:flex-row sm:items-end gap-2">
                        <div>
                          <label className="block text-xs text-[#5B6478] mb-1" htmlFor="client-paid-on">Date received</label>
                          <input
                            id="client-paid-on" type="date"
                            value={clientPayment.paid_on}
                            max={new Date().toLocaleDateString('en-CA')}
                            onChange={(e) => setClientPayment((p) => ({ ...p, paid_on: e.target.value }))}
                            className="input sm:w-40"
                          />
                        </div>
                        <div className="flex-1 min-w-0">
                          <label className="block text-xs text-[#5B6478] mb-1" htmlFor="client-receipt">Transfer slip <span>(optional, PDF or picture)</span></label>
                          <input
                            id="client-receipt" key={clientPayment.receipt ? 'has-receipt' : 'no-receipt'} type="file"
                            accept=".pdf,.png,.jpg,.jpeg,.webp"
                            onChange={(e) => setClientPayment((p) => ({ ...p, receipt: e.target.files?.[0] || null }))}
                            className="block w-full text-sm text-[#5B6478] file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border-0 file:bg-white file:text-[#0A1748] file:font-semibold"
                          />
                        </div>
                        <button type="submit" disabled={recordingClientPayment || !clientPayment.amount || !clientPayment.reference.trim()} className="btn-primary btn-sm whitespace-nowrap">
                          {recordingClientPayment ? <Loader2 size={13} className="animate-spin" /> : <CreditCard size={13} />} Mark as paid
                        </button>
                      </div>
                    </form>
                    )}

                    {escrowLoaded && selectedEscrow.payments?.length > 0 && (
                      <div>
                        <p className="text-xs uppercase font-semibold tracking-wider text-[#5B6478] mb-1">Payments received</p>
                        <ul className="divide-y divide-[rgba(10,23,72,0.08)] border-y border-[rgba(10,23,72,0.08)] text-sm">
                          {selectedEscrow.payments.map((p) => (
                            <li key={p.id} className="py-2 flex justify-between gap-3">
                              <span className="min-w-0">
                                {formatDate(p.paid_at || p.created_at)} · <span className="font-mono text-xs">{p.reference || `TX-${p.id}`}</span>
                                {p.has_receipt && (
                                  <a href={`${api.defaults.baseURL}/payments/receipts/${p.id}/`} target="_blank" rel="noopener noreferrer"
                                    className="ml-2 inline-flex items-center gap-1 text-xs font-semibold text-[#00729F] hover:underline">
                                    <Paperclip size={12} /> Slip
                                  </a>
                                )}
                                {p.has_official_receipt && (
                                  <button type="button" onClick={() => downloadReceipt(p).catch((err) => showToast(getErrorMessage(err, 'Could not download the receipt.'), 'error'))}
                                    className="ml-2 inline-flex items-center gap-1 text-xs font-semibold text-[#00729F] hover:underline">
                                    <FileText size={12} /> Official receipt
                                  </button>
                                )}
                                {p.is_test && <span className="ml-2 badge bg-amber-50 border-amber-200 text-amber-800 text-[10px]">Test, no real money</span>}
                              </span>
                              <strong className="text-[#0B1E63] whitespace-nowrap">{formatMoney(p.amount)}</strong>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>

                  {/* Milestone plan (managed escrow) - required before the match can be finalized */}
                  <div className="pt-4 border-t border-[rgba(10,23,72,0.08)]">
                    <div className="flex flex-wrap justify-between items-center gap-2 mb-1">
                      <h3 className="font-semibold flex items-center gap-2"><Flag size={15} className="text-[#00AEEF]" /> Milestone plan</h3>
                      <span className={`text-sm font-medium ${milestonePercentTotal === 100 ? 'text-emerald-700' : 'text-amber-700'}`}>{milestonePercentTotal}% of student pool</span>
                    </div>
                    <p className="text-xs text-[#5B6478] mb-3">
                      Percentages are of the student pool - the {formatMoney(selectedCampaign.budget)} project fee minus UniPact&apos;s cut.
                      They must add up to 100, and the plan can&apos;t change once the match is finalized.
                    </p>
                    <div className="space-y-2">
                      {milestoneRows.map((row, i) => (
                        <div key={i} className="flex items-center gap-2">
                          <input
                            value={row.title}
                            onChange={(e) => updateMilestoneRow(i, { title: e.target.value })}
                            placeholder={`Milestone ${i + 1} title`}
                            disabled={selectedCampaign.is_match_finalized}
                            className="input flex-1"
                          />
                          <div className="relative w-24 shrink-0">
                            <input
                              type="number" min="0" max="100" step="0.01"
                              value={row.percentage}
                              onChange={(e) => updateMilestoneRow(i, { percentage: e.target.value })}
                              disabled={selectedCampaign.is_match_finalized}
                              className="input pr-6 text-right"
                            />
                            <span className="absolute right-2.5 top-1/2 -translate-y-1/2 text-xs text-[#5B6478]">%</span>
                          </div>
                          {milestoneRows.length > 1 && !selectedCampaign.is_match_finalized && (
                            <button type="button" onClick={() => removeMilestoneRow(i)} className="p-2 text-[#5B6478] hover:text-red-600 shrink-0" aria-label="Remove milestone">
                              <X size={15} />
                            </button>
                          )}
                        </div>
                      ))}
                    </div>
                    {!selectedCampaign.is_match_finalized && (
                      <div className="flex flex-wrap gap-3 mt-3">
                        <button type="button" onClick={addMilestoneRow} className="btn-secondary btn-sm">+ Add milestone</button>
                        <button
                          type="button"
                          onClick={saveMilestonePlan}
                          disabled={savingMilestonePlan || milestonePercentTotal !== 100 || milestoneRows.some((r) => !r.title.trim())}
                          className="btn-primary btn-sm"
                        >
                          {savingMilestonePlan ? <Loader2 size={13} className="animate-spin" /> : <Flag size={13} />} Save milestone plan
                        </button>
                      </div>
                    )}
                    {planUnsaved && (
                      <p className="flex items-start gap-1.5 mt-3 text-xs text-amber-800">
                        <AlertCircle size={13} className="shrink-0 mt-0.5" />
                        {savedPlan.length > 0
                          ? 'You have changes to this plan that are not saved yet.'
                          : selectedCampaign.status === 'MATCHED'
                            ? 'No milestone plan is saved for this project, so the client cannot confirm the team. Save it now.'
                            : 'This plan is not saved yet. It is saved when you send the match.'}
                      </p>
                    )}
                    {selectedCampaign.milestones?.length > 0 && selectedCampaign.is_match_finalized && (
                      <p className="text-xs text-[#5B6478] mt-2">Locked in - {selectedCampaign.milestones.length} milestone(s) set.</p>
                    )}
                  </div>

                  <div className="space-y-4 pt-4 border-t border-[rgba(10,23,72,0.08)]">
                    <div>
                      <label className="field-label" htmlFor="match-notes">Note for the client and students</label>
                      <textarea id="match-notes" value={matchNotes} onChange={(e) => setMatchNotes(e.target.value)} rows={3} className="input" placeholder="e.g. Ahmad leads the build based on his Django experience; Farhan handles UI." />
                    </div>
                    {selectedCampaign.awaiting_student_acceptance && (
                      <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-3">
                        Waiting for the students to accept. The client is asked to confirm once everyone has. Changing the selection withdraws offers from anyone you untick.
                      </p>
                    )}
                    {!canAssign && <p className="text-sm text-[#5B6478]">This project is {selectedCampaign.status.toLowerCase().replace('_', ' ')}, so the team can no longer be changed.</p>}
                    {canAssign && !quotationAccepted && !selectedCampaign.is_volunteer && (
                      <label className="flex items-start gap-2 text-sm bg-amber-50 border border-amber-200 rounded-lg p-3 text-amber-900 cursor-pointer">
                        <input type="checkbox" checked={matchWithoutQuotation} onChange={(e) => setMatchWithoutQuotation(e.target.checked)} className="mt-0.5 accent-[#00AEEF]" />
                        <span>The client hasn&apos;t accepted a quotation yet, so students can&apos;t be matched. Tick to <strong>match without an accepted quotation</strong> for a special case.</span>
                      </label>
                    )}
                    <div className="flex flex-col sm:flex-row gap-3">
                      <button onClick={handleAssignMatch} disabled={!canAssign || matchSubmitting || selectedStudentIds.length === 0} className="btn-primary flex-1">
                        {matchSubmitting ? <Loader2 size={15} className="animate-spin" /> : <UserCheck size={15} />}
                        {selectedCampaign.status === 'MATCHED' ? 'Update match' : 'Match selected students'}
                      </button>
                      {selectedCampaign.status === 'MATCHED' && !selectedCampaign.awaiting_student_acceptance && (
                        <button
                          onClick={() => setConfirmState({
                            isOpen: true,
                            title: 'Lock this match?',
                            message: `This starts "${selectedCampaign.title}" on behalf of the client. Normally the client confirms the match themselves.`,
                            confirmText: 'Lock & start project',
                            onConfirm: finalizeMatch,
                          })}
                          disabled={matchSubmitting}
                          className="btn-navy"
                        >
                          <Lock size={15} /> Lock & start
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              )}
            </section>
          </div>
        )}

        {activeTab === 'impact' && <AdminImpactPanel />}
        {activeTab === 'learning' && <AdminLearningPanel />}
        {activeTab === 'documents' && <AdminDocumentsPanel />}
        {activeTab === 'outreach' && <AdminOutreachPanel onSummary={setOutreachSummary} />}

        {/* PAYOUTS MANAGEMENT */}
        {activeTab === 'payouts' && (
          <div className="space-y-6">
            {/* Stats row */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="card p-5 bg-white border border-[rgba(10,23,72,0.1)] flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between text-[#5B6478] mb-1">
                    <span className="text-xs font-medium">Total Disbursed</span>
                    <Wallet size={16} className="text-emerald-600" />
                  </div>
                  <p className="font-heading font-extrabold text-2xl text-emerald-700">
                    {formatMoney(payoutsData.total_disbursed)}
                  </p>
                </div>
                <p className="text-xs text-[#5B6478] mt-2 flex items-center gap-1">
                  <CheckCircle2 size={12} className="text-emerald-600" /> Disbursed to student bank accounts
                </p>
              </div>

              <div className="card p-5 bg-white border border-[rgba(10,23,72,0.1)] flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between text-[#5B6478] mb-1">
                    <span className="text-xs font-medium">Pending Milestone Escrow</span>
                    <Clock size={16} className="text-[#00729F]" />
                  </div>
                  <p className="font-heading font-extrabold text-2xl text-[#00729F]">
                    {formatMoney(payoutsData.total_pending)}
                  </p>
                </div>
                <p className="text-xs text-[#5B6478] mt-2 flex items-center gap-1">
                  <Clock size={12} /> Held for completed or active milestones
                </p>
              </div>

              <div className="card p-5 bg-white border border-[rgba(10,23,72,0.1)] flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between text-[#5B6478] mb-1">
                    <span className="text-xs font-medium">Ready for Bank Transfer</span>
                    <CreditCard size={16} className="text-[#0B1E63]" />
                  </div>
                  <p className="font-heading font-extrabold text-2xl text-[#0B1E63]">
                    {payoutsData.count_ready}
                  </p>
                </div>
                <p className="text-xs text-amber-700 mt-2 font-medium">
                  Requires online banking transfer & ref entry
                </p>
              </div>
            </div>

            {/* Payouts Table */}
            <div className="card overflow-hidden">
              <div className="p-4 sm:p-5 border-b border-[rgba(10,23,72,0.08)] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h3 className="font-heading font-bold text-lg text-[#0A1748]">Student Milestone Payout Registry</h3>
                  <p className="text-xs text-[#5B6478] mt-0.5">Disburse milestone stipends from client escrow to students via Malaysian bank transfer.</p>
                </div>
                <div className="flex gap-1" role="group" aria-label="Filter payouts">
                  {[
                    ['', 'All'],
                    ['PROCESSING', 'Ready for Transfer'],
                    ['PAID', 'Disbursed'],
                    ['PENDING', 'Awaiting Bank'],
                  ].map(([val, label]) => (
                    <button
                      key={val}
                      onClick={() => setPayoutFilter(val)}
                      className={`px-2.5 py-1 rounded-full text-xs font-semibold border transition-colors ${
                        payoutFilter === val
                          ? 'bg-[#0B1E63] text-white border-[#0B1E63]'
                          : 'bg-white text-[#5B6478] border-[rgba(10,23,72,0.15)] hover:text-[#0A1748]'
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              {payoutsLoading ? (
                <div className="p-12 text-center text-[#5B6478] text-sm">
                  <Loader2 size={20} className="animate-spin inline mr-2 text-[#00AEEF]" /> Loading payouts...
                </div>
              ) : !payoutsData.payouts || payoutsData.payouts.length === 0 ? (
                <div className="p-12 text-center text-[#5B6478] text-sm">
                  <Inbox className="mx-auto mb-2 opacity-50" size={28} />
                  No payout records found in this view.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-[#F5F7FC] text-xs font-semibold text-[#5B6478] uppercase tracking-wider border-b border-[rgba(10,23,72,0.08)]">
                      <tr>
                        <th className="px-4 py-3">Student</th>
                        <th className="px-4 py-3">Project & Amount</th>
                        <th className="px-4 py-3">Malaysian Bank Details</th>
                        <th className="px-4 py-3">Status</th>
                        <th className="px-4 py-3 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[rgba(10,23,72,0.06)] bg-white">
                      {payoutsData.payouts.map((p) => {
                        const hasBank = !!(p.bank_name && p.bank_account_number);
                        return (
                          <tr key={p.id} className="hover:bg-[#F8FAFD] transition-colors">
                            <td className="px-4 py-3.5">
                              <p className="font-semibold text-[#0A1748]">{p.student_name}</p>
                              <p className="text-xs text-[#5B6478]">{p.student_email}</p>
                            </td>
                            <td className="px-4 py-3.5">
                              <p className="font-medium text-[#0A1748]">{p.campaign_title}</p>
                              {p.milestone_title && <p className="text-xs text-[#5B6478]">Milestone: {p.milestone_title}</p>}
                              <p className="font-heading font-extrabold text-[#0B1E63] mt-0.5">
                                {formatMoney(p.amount)}
                              </p>
                              {/* Talent Agreement 4.2: paid within 7 working days of acceptance */}
                              {!p.paid_at && p.due_at && (
                                <p className={`text-xs mt-0.5 ${p.is_overdue ? 'text-red-700 font-semibold' : 'text-[#5B6478]'}`}>
                                  {p.is_overdue ? 'Overdue: was due ' : 'Pay by '}{formatDate(p.due_at)}
                                </p>
                              )}
                            </td>
                            <td className="px-4 py-3.5">
                              {hasBank ? (
                                <div className="text-xs">
                                  <p className="font-semibold text-[#0A1748]">{p.bank_name}</p>
                                  <p className="font-mono text-[#5B6478]">{p.bank_account_number}</p>
                                  <p className="text-[#5B6478]">{p.bank_account_holder_name}</p>
                                  {p.duitnow_id && <p className="text-[11px] text-[#00729F]">DuitNow: {p.duitnow_id}</p>}
                                </div>
                              ) : (
                                <span className="text-xs text-amber-700 italic flex items-center gap-1">
                                  <AlertCircle size={13} /> Bank details pending
                                </span>
                              )}
                            </td>
                            <td className="px-4 py-3.5">
                              <StatusBadge status={p.status} label={p.status === 'PENDING' ? 'Awaiting bank details' : undefined} />
                              {p.status === 'PAID' && p.transfer_reference && (
                                <p className="text-[11px] font-mono text-[#5B6478] mt-1">Ref: {p.transfer_reference}</p>
                              )}
                              {p.status === 'PROCESSING' && p.bank_details_changed_at && (
                                <p className="text-[11px] text-amber-800 mt-1 flex items-center gap-1">
                                  <AlertCircle size={11} /> Bank details changed {formatDate(p.bank_details_changed_at)}
                                </p>
                              )}
                            </td>
                            <td className="px-4 py-3.5 text-right">
                              {p.status === 'PROCESSING' && (
                                <button
                                  onClick={() => {
                                    setSelectedPayout(p);
                                    setTransferRef('');
                                    setPayoutNotes('');
                                    setConfirmBankChange(false);
                                  }}
                                  className="btn-primary btn-sm whitespace-nowrap"
                                >
                                  <CreditCard size={13} /> Record Transfer
                                </button>
                              )}
                              {p.status === 'PAID' && (
                                <span className="text-xs text-emerald-600 font-medium">
                                  Completed {p.paid_at ? formatDate(p.paid_at) : ''}
                                </span>
                              )}
                              {p.status === 'PENDING' && (
                                <span className="text-xs text-[#5B6478]">
                                  Waiting on student
                                </span>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {/* IMPACT LEDGERS */}
        {activeTab === 'ledgers' && (
          <section className="card overflow-hidden">
            <div className="p-5 border-b border-[rgba(10,23,72,0.08)]">
              <h3 className="font-heading font-bold text-lg text-[#0A1748]">Verified Impact Ledgers</h3>
              <p className="text-xs text-[#5B6478] mt-0.5">
                Publish a ledger once the client has signed, the student has submitted their part, and their payout is disbursed.
                You can&apos;t edit either side&apos;s words - that&apos;s what keeps it verified.
              </p>
            </div>
            {ledgersLoading ? (
              <div className="p-12 text-center text-[#5B6478] text-sm"><Loader2 size={20} className="animate-spin inline mr-2 text-[#00AEEF]" /> Loading ledgers...</div>
            ) : ledgers.length === 0 ? (
              <div className="p-12 text-center text-[#5B6478] text-sm">
                <Inbox className="mx-auto mb-2 opacity-50" size={28} />
                No ledgers yet. One is created for each student when a project is completed.
              </div>
            ) : (
              <ul className="divide-y divide-[rgba(10,23,72,0.08)]">
                {ledgers.map((l) => {
                  const published = l.status === 'PUBLISHED';
                  return (
                    <li key={l.slug} className="p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold text-[#0A1748]">{l.student_name}</span>
                          {published
                            ? <StatusBadge status="COMPLETED" label="Published" />
                            : <StatusBadge status={l.readiness.ready ? 'ACCEPTED' : 'PENDING'} label={l.readiness.ready ? 'Ready to publish' : 'In progress'} />}
                        </div>
                        <p className="text-sm text-[#5B6478]">{l.project_title} · {l.client_name} · <span className="font-mono text-xs">{l.slug}</span></p>
                        {!published && (
                          <ul className="flex flex-wrap gap-x-4 gap-y-1 mt-1.5 text-xs">
                            {LEDGER_CHECKS.map(([key, label]) => (
                              <li key={key} className={`flex items-center gap-1 ${l.readiness[key] ? 'text-emerald-700' : 'text-amber-800'}`}>
                                {l.readiness[key] ? <CheckCircle2 size={12} /> : <Clock size={12} />} {label}
                              </li>
                            ))}
                          </ul>
                        )}
                        {published && <p className="text-xs text-[#5B6478] mt-1">Published {formatDate(l.published_at)}</p>}
                      </div>
                      <div className="flex gap-2 shrink-0">
                        <a href={`/ledger/${l.slug}`} target="_blank" rel="noreferrer" className="btn-secondary btn-sm"><Eye size={13} /> Preview</a>
                        {published ? (
                          <button onClick={() => setLedgerPublished(l, false)} disabled={ledgerBusy === l.slug} className="btn-secondary btn-sm">Unpublish</button>
                        ) : (
                          <button onClick={() => setLedgerPublished(l, true)} disabled={!l.readiness.ready || ledgerBusy === l.slug} className="btn-primary btn-sm">
                            {ledgerBusy === l.slug ? <Loader2 size={13} className="animate-spin" /> : <Award size={13} />} Publish
                          </button>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        )}
      </main>

      {/* Modal to record bank transfer disbursement */}
      <Modal
        isOpen={!!selectedPayout}
        onClose={() => setSelectedPayout(null)}
        title="Record Bank Transfer Payout"
      >
        {selectedPayout && (
          <form onSubmit={handleRecordPayout} className="space-y-4">
            <div className="p-4 rounded-xl bg-[#F5F8FE] border border-[rgba(10,23,72,0.08)] space-y-2">
              <div className="flex justify-between items-center text-sm">
                <span className="text-[#5B6478]">Recipient Student:</span>
                <span className="font-bold text-[#0A1748]">{selectedPayout.student_name}</span>
              </div>
              <div className="flex justify-between items-center text-sm">
                <span className="text-[#5B6478]">Project:</span>
                <span className="font-semibold text-[#0A1748]">{selectedPayout.campaign_title}</span>
              </div>
              <div className="flex justify-between items-center text-sm">
                <span className="text-[#5B6478]">Stipend Amount:</span>
                <span className="font-heading font-extrabold text-lg text-[#0B1E63]">{formatMoney(selectedPayout.amount)}</span>
              </div>
              <div className="pt-2 border-t border-[rgba(10,23,72,0.08)] text-xs text-[#5B6478]">
                <p><strong>Bank:</strong> {selectedPayout.bank_name || 'Not specified'}</p>
                <p><strong>Account Number:</strong> <span className="font-mono">{selectedPayout.bank_account_number}</span></p>
                <p><strong>Account Holder:</strong> {selectedPayout.bank_account_holder_name}</p>
                {selectedPayout.duitnow_id && <p><strong>DuitNow ID:</strong> {selectedPayout.duitnow_id}</p>}
              </div>
            </div>

            {selectedPayout.bank_details_changed_at && (
              <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-sm text-amber-900 space-y-2">
                <p className="flex items-start gap-2">
                  <AlertCircle size={16} className="shrink-0 mt-0.5" />
                  <span>
                    {selectedPayout.student_name} changed these bank details on {formatDate(selectedPayout.bank_details_changed_at)},
                    after this payout was approved. Contact them on a channel you already trust to confirm it&apos;s really their account.
                  </span>
                </p>
                <label className="flex items-center gap-2 font-medium cursor-pointer">
                  <input type="checkbox" checked={confirmBankChange} onChange={(e) => setConfirmBankChange(e.target.checked)} className="w-4 h-4 accent-[#00AEEF]" />
                  I&apos;ve confirmed the new account with the student
                </label>
              </div>
            )}

            <div>
              <label className="field-label" htmlFor="p-ref">Bank Transfer Reference <span className="text-red-500">*</span></label>
              <input
                id="p-ref"
                required
                placeholder="e.g. MBB-20260918-883921 or DuitNow Ref"
                value={transferRef}
                onChange={(e) => setTransferRef(e.target.value)}
                className="input font-mono"
              />
              <p className="field-hint">Enter the transaction reference from your Maybank2u, CIMB Clicks, or corporate banking receipt.</p>
            </div>

            <div>
              <label className="field-label" htmlFor="p-notes">Admin Notes (optional)</label>
              <input
                id="p-notes"
                placeholder="e.g. Disbursed via instant transfer"
                value={payoutNotes}
                onChange={(e) => setPayoutNotes(e.target.value)}
                className="input"
              />
            </div>

            <div className="flex justify-end gap-3 pt-3 border-t border-[rgba(10,23,72,0.08)]">
              <button type="button" onClick={() => setSelectedPayout(null)} className="btn-secondary">
                Cancel
              </button>
              <button type="submit" disabled={recordingPayout || !transferRef.trim() || (!!selectedPayout.bank_details_changed_at && !confirmBankChange)} className="btn-primary">
                {recordingPayout ? <><Loader2 size={15} className="animate-spin" /> Recording…</> : 'Confirm & Notify Student'}
              </button>
            </div>
          </form>
        )}
      </Modal>

      {createAccountOpen && (
        <AdminCreateAccountModal
          isOpen
          initialRole={entityFilters.role === 'COMPANY' ? 'COMPANY' : 'STUDENT'}
          onClose={() => setCreateAccountOpen(false)}
          onCreated={(account) => {
            // Show the new account in its own type's list (team members aren't listed in the Users tab)
            if (account.role === 'ADMIN') return;
            if (account.role !== entityFilters.role) updateFilters({ role: account.role, rank: '', tier: '', search: '' });
            else fetchEntities();
          }}
          onView={(id) => { setCreateAccountOpen(false); setDetailUserId(id); }}
          onPostProject={(account) => { setCreateAccountOpen(false); setPostProject({ client: { id: account.id, name: account.name } }); }}
        />
      )}

      {postProject && (
        <AdminPostProjectModal
          initialClient={postProject.client}
          onClose={() => setPostProject(false)}
          onPosted={(campaign) => {
            setPostProject(false);
            showToast(`Posted "${campaign.title}" for ${campaign.company_name}. Match students to it now.`, 'success');
            setActiveTab('matchmaking');
            setCampaignFilter('OPEN');
            fetchMatchmakingData();
            handleSelectCampaign(campaign);
          }}
        />
      )}

      {detailUserId && (
        <AdminUserModal
          key={detailUserId}
          userId={detailUserId}
          onClose={() => setDetailUserId(null)}
          onVerdict={confirmVerdict}
          verdictBusy={verdictLoading !== null}
          onChanged={() => {
            fetchDashboardData();
            if (activeTab === 'entities') fetchEntities();
          }}
        />
      )}

      <ConfirmationModal

        isOpen={confirmState.isOpen}
        onClose={() => setConfirmState((s) => ({ ...s, isOpen: false }))}
        onConfirm={confirmState.onConfirm || (() => {})}
        title={confirmState.title}
        message={confirmState.message}
        confirmText={confirmState.confirmText}
        isDanger={confirmState.isDanger}
      />
    </div>
  );
};

export default AdminDashboard;
