import React, { useCallback, useEffect, useState } from 'react';
import { Ban, CheckCircle2, ChevronLeft, ChevronRight, Eye, Loader2, Search, Send, UserPlus } from 'lucide-react';
import api from '../api/client';
import { useToast } from '../context/ToastContext';
import { useDebounced } from '../hooks/useDebounced';
import { getErrorMessage } from '../utils/format';

// Each type of account the hub lists, and what its details column shows
const TYPES = {
  STUDENT: { plural: 'students', details: 'University · track', canCreate: true },
  COMPANY: { plural: 'clients', details: 'Type', canCreate: true },
  // The postponed club sponsorship accounts (SRS v2.2.1); clubs hiring students are clients
  CLUB: { plural: 'sponsorship clubs', details: 'University · rank', canCreate: false },
};

const AccountStatus = ({ ent }) => {
  if (ent.status !== 'Active') return <span className="inline-flex items-center gap-1 text-red-600"><Ban size={14} /> Blocked</span>;
  if (ent.invited) {
    return (
      <span className="inline-flex items-center gap-1 text-amber-700" title="Created by an admin. They haven't set a password from the email yet.">
        <Send size={14} /> Invited
      </span>
    );
  }
  return <span className="inline-flex items-center gap-1 text-emerald-700"><CheckCircle2 size={14} /> Active</span>;
};

// One type of account (the Students, Clients or Sponsorship clubs section): search, open someone's details,
// block or unblock. `version` changes when an account is added or edited elsewhere in the hub, to load the
// list again; `confirm` opens the hub's confirmation dialog.
const AdminUsersPanel = ({ role, version, onView, onCreate, confirm }) => {
  const { showToast } = useToast();
  const type = TYPES[role];
  const [entities, setEntities] = useState([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageInfo, setPageInfo] = useState({ next: false, prev: false, count: 0 });
  const [filters, setFilters] = useState({ rank: '', tier: '', search: '' });
  const debouncedSearch = useDebounced(filters.search);

  const fetchEntities = useCallback(async () => {
    setLoading(true);
    try {
      const params = { page, role };
      if (debouncedSearch) params.search = debouncedSearch;
      if (role === 'CLUB' && filters.rank) params.club_profile__rank = filters.rank;
      if (role === 'COMPANY' && filters.tier) params.company_profile__tier = filters.tier;

      const res = await api.get('/users/admin/entities/', { params });
      setEntities(res.data.results || []);
      setPageInfo({ next: !!res.data.next, prev: !!res.data.previous, count: res.data.count || 0 });
    } catch (err) {
      if (err.response?.status === 404 && page > 1) {
        setPage(1); // page no longer exists after filtering
      } else {
        showToast(getErrorMessage(err, 'Could not load users.'), 'error');
      }
    } finally {
      setLoading(false);
    }
  }, [page, role, debouncedSearch, filters.rank, filters.tier, showToast]);

  useEffect(() => {
    fetchEntities();
  }, [fetchEntities, version]);

  const updateFilters = (changes) => {
    setFilters((f) => ({ ...f, ...changes }));
    setPage(1);
  };

  const handleBlockUser = (ent) => {
    const blocking = ent.status === 'Active';
    confirm({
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

  const emptyMessage = filters.search ? 'No one matches this search.' : `No ${type.plural} yet.`;

  return (
    <div className="space-y-5">
      <div className="card p-5 flex flex-wrap gap-4 items-end">
        <div className="flex-1 min-w-[220px]">
          <label className="field-label" htmlFor="entity-search">Search {type.plural}</label>
          <div className="relative">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-[#5B6478]" />
            <input id="entity-search" type="search" placeholder="Name or email" className="input pl-9" value={filters.search} onChange={(e) => updateFilters({ search: e.target.value })} />
          </div>
        </div>
        {role === 'CLUB' && (
          <div>
            <label className="field-label" htmlFor="entity-rank">Club rank</label>
            <select id="entity-rank" className="input" value={filters.rank} onChange={(e) => updateFilters({ rank: e.target.value })}>
              <option value="">All ranks</option>
              {['S', 'A', 'B', 'C'].map((r) => <option key={r} value={r}>{r}-class</option>)}
            </select>
          </div>
        )}
        {role === 'COMPANY' && (
          <div>
            <label className="field-label" htmlFor="entity-tier">Plan</label>
            <select id="entity-tier" className="input" value={filters.tier} onChange={(e) => updateFilters({ tier: e.target.value })}>
              <option value="">All plans</option>
              <option value="FREE">Free</option>
              <option value="PRO">Pro</option>
            </select>
          </div>
        )}
        {type.canCreate && (
          <button type="button" onClick={() => onCreate(role)} className="btn-primary">
            <UserPlus size={16} /> Create account
          </button>
        )}
      </div>

      <div className="card overflow-hidden">
        {/* Phones: one card per user instead of a sideways-scrolling table */}
        <ul className="lg:hidden divide-y divide-[rgba(10,23,72,0.08)]">
          {loading ? (
            <li className="p-10 text-center text-sm text-[#5B6478]"><Loader2 size={18} className="animate-spin inline mr-2 text-[#00AEEF]" /> Loading users…</li>
          ) : entities.length === 0 ? (
            <li className="p-10 text-center text-sm text-[#5B6478]">{emptyMessage}</li>
          ) : (
            entities.map((ent) => (
              <li key={ent.id} className="p-4 text-sm">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <button type="button" onClick={() => onView(ent.id)} className="font-semibold break-words text-left hover:text-[#00729F] hover:underline underline-offset-2">{ent.entity_name}</button>
                    <div className="text-[#5B6478] break-all">{ent.email}</div>
                  </div>
                </div>
                {ent.details && ent.details !== '-' && <div className="text-xs text-[#5B6478] mt-1.5">{ent.details}</div>}
                <div className="flex items-center justify-between gap-3 mt-3">
                  <AccountStatus ent={ent} />
                  <div className="flex gap-2">
                    <button type="button" onClick={() => onView(ent.id)} className="btn-secondary btn-sm"><Eye size={13} /> View</button>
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
                <th className="px-4 py-3 font-semibold">{type.details}</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[rgba(10,23,72,0.08)]">
              {loading ? (
                <tr><td colSpan="5" className="p-10 text-center text-[#5B6478]"><Loader2 size={18} className="animate-spin inline mr-2 text-[#00AEEF]" /> Loading users…</td></tr>
              ) : entities.length === 0 ? (
                <tr><td colSpan="5" className="p-10 text-center text-[#5B6478]">{emptyMessage}</td></tr>
              ) : (
                entities.map((ent) => (
                  <tr key={ent.id} className="hover:bg-[#F5F7FC]/60">
                    <td className="px-4 py-3 font-semibold">
                      <button type="button" onClick={() => onView(ent.id)} className="text-left hover:text-[#00729F] hover:underline underline-offset-2">{ent.entity_name}</button>
                    </td>
                    <td className="px-4 py-3 text-[#5B6478]">{ent.email}</td>
                    <td className="px-4 py-3 text-[#5B6478]">{ent.details}</td>
                    <td className="px-4 py-3"><AccountStatus ent={ent} /></td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <button type="button" onClick={() => onView(ent.id)} className="btn-secondary btn-sm mr-2"><Eye size={13} /> View</button>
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
          <span>{pageInfo.count} {pageInfo.count === 1 ? 'account' : 'accounts'} · page {page}</span>
          <div className="flex gap-2">
            <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={!pageInfo.prev} className="btn-secondary btn-sm" aria-label="Previous page"><ChevronLeft size={15} /></button>
            <button onClick={() => setPage((p) => p + 1)} disabled={!pageInfo.next} className="btn-secondary btn-sm" aria-label="Next page"><ChevronRight size={15} /></button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default AdminUsersPanel;
