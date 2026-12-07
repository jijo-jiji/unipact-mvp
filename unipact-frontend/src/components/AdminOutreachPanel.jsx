import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Copy, ExternalLink, Loader2, MessageCircle, MoreHorizontal, StickyNote, Undo2, XCircle } from 'lucide-react';
import api from '../api/client';
import { useToast } from '../context/ToastContext';
import { formatDate, getErrorMessage } from '../utils/format';

// WhatsApp messages prepared in the founders' vault. People send them from their own phone; the app only
// opens WhatsApp with the text typed and records what was done. The vault picks the results up every 15 minutes.

const OWNERS = [
  ['AZIZI', 'Azizi'],
  ['AKIF', 'Akif'],
  ['NAQIIB', 'Naqiib'],
];
const STATUSES = [
  ['OPEN', 'To send'],
  ['SENT', 'Sent'],
  ['STOPPED', 'Stopped'],
];
const STORAGE_KEY = 'unipact.outreach.filters';
const UNDO_SECONDS = 10;

const readFilters = () => {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) || {};
  } catch {
    return {};
  }
};

const saveFilters = (filters) => {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(filters));
  } catch {
    // private browsing: the choice just isn't remembered
  }
};

const Chip = ({ active, onClick, children }) => (
  <button
    type="button"
    onClick={onClick}
    aria-pressed={active}
    className={`px-3 py-2 sm:py-1.5 rounded-full text-sm font-semibold border transition-colors ${
      active
        ? 'bg-[#0B1E63] border-[#0B1E63] text-white'
        : 'bg-white border-[rgba(10,23,72,0.15)] text-[#0A1748] hover:border-[#00AEEF]'
    }`}
  >
    {children}
  </button>
);

const OutreachCard = ({ item, onAct, onNote, busy }) => {
  const [expanded, setExpanded] = useState(false);
  const [asked, setAsked] = useState(false); // "Did you send it?" after the WhatsApp button
  const [menuOpen, setMenuOpen] = useState(false);
  const [editingNote, setEditingNote] = useState(false);
  const [note, setNote] = useState(item.note || '');
  const { showToast } = useToast();
  const hasPhone = Boolean(item.phone);
  const isOpen = item.status === 'OPEN';

  const copyMessage = async () => {
    try {
      await navigator.clipboard.writeText(item.message);
      showToast('Message copied.', 'success');
    } catch {
      showToast('Could not copy. Press and hold the message to copy it.', 'error');
    }
  };

  const saveNote = async () => {
    const ok = await onNote(item, note.trim());
    if (ok) setEditingNote(false);
  };

  return (
    <li className="card p-4 sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 text-xs text-[#5B6478] mb-1">
            {item.day != null && <span className="font-semibold text-[#00729F]">Day {item.day}</span>}
            <span className={`badge px-2 py-0 ${item.kind === 'PARTNER' ? 'bg-violet-50 border-violet-200 text-violet-800' : 'bg-[#F5F7FC] border-[rgba(10,23,72,0.12)] text-[#0A1748]'}`}>
              {item.kind === 'PARTNER' ? 'Partner' : 'Lead'}
            </span>
            {item.offer && <span className="badge px-2 py-0 bg-cyan-50 border-cyan-200 text-[#00729F]">{item.offer}</span>}
            <span>{OWNERS.find(([k]) => k === item.owner)?.[1]}</span>
          </div>
          <h3 className="font-heading font-bold text-lg leading-snug break-words">{item.company}</h3>
        </div>
        <div className="relative shrink-0">
          <button
            type="button"
            onClick={() => setMenuOpen((v) => !v)}
            aria-label="More actions"
            aria-expanded={menuOpen}
            className="p-2 -m-1 rounded-md text-[#5B6478] hover:bg-[#F5F7FC] hover:text-[#0A1748]"
          >
            <MoreHorizontal size={20} />
          </button>
          {menuOpen && (
            <div className="absolute right-0 top-full mt-1 z-10 w-48 card py-1 shadow-lg" role="menu">
              {item.status !== 'STOPPED' && (
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => { setMenuOpen(false); onAct(item, 'stop'); }}
                  className="w-full flex items-center gap-2 px-3 py-2.5 text-sm text-left text-red-700 hover:bg-red-50"
                >
                  <XCircle size={16} /> They said stop
                </button>
              )}
              <button
                type="button"
                role="menuitem"
                onClick={() => { setMenuOpen(false); setEditingNote(true); }}
                className="w-full flex items-center gap-2 px-3 py-2.5 text-sm text-left hover:bg-[#F5F7FC]"
              >
                <StickyNote size={16} /> {item.note ? 'Edit note' : 'Add note'}
              </button>
            </div>
          )}
        </div>
      </div>

      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="mt-3 w-full text-left rounded-lg bg-[#F5F7FC] border border-[rgba(10,23,72,0.08)] p-3"
        aria-expanded={expanded}
      >
        <p className={`text-sm whitespace-pre-line break-words ${expanded ? '' : 'line-clamp-4'}`}>{item.message}</p>
        <span className="block mt-1 text-xs font-semibold text-[#00729F]">{expanded ? 'Show less' : 'Show all'}</span>
      </button>

      {item.note && !editingNote && (
        <p className="mt-2 text-sm text-[#5B6478]"><span className="font-semibold text-[#0A1748]">Note:</span> {item.note}</p>
      )}

      {editingNote && (
        <div className="mt-3">
          <textarea
            className="input min-h-20"
            value={note}
            maxLength={1000}
            onChange={(e) => setNote(e.target.value)}
            placeholder="e.g. replied, wants a call Friday"
            aria-label="Note"
          />
          <div className="mt-2 flex gap-2">
            <button type="button" className="btn-navy btn-sm" onClick={saveNote} disabled={busy}>Save note</button>
            <button type="button" className="btn-secondary btn-sm" onClick={() => { setNote(item.note || ''); setEditingNote(false); }}>Cancel</button>
          </div>
        </div>
      )}

      {isOpen && !asked && (
        <div className="mt-4 flex flex-col sm:flex-row gap-2">
          <a
            href={item.wa_url}
            target="_blank"
            rel="noopener noreferrer"
            onClick={() => setAsked(true)}
            className="btn flex-1 py-3.5 text-base bg-emerald-700 text-white shadow-sm hover:bg-emerald-800"
          >
            {hasPhone ? <><MessageCircle size={20} /> Open WhatsApp</> : <><ExternalLink size={20} /> Open link</>}
          </a>
          {!hasPhone && (
            <button type="button" onClick={copyMessage} className="btn-secondary py-3.5">
              <Copy size={18} /> Copy message
            </button>
          )}
        </div>
      )}

      {isOpen && asked && (
        <div className="mt-4 rounded-lg border border-[#00AEEF]/40 bg-cyan-50/60 p-3">
          <p className="font-semibold text-sm mb-2">Did you send it?</p>
          <div className="flex gap-2">
            <button type="button" className="btn-primary flex-1 py-3" onClick={() => onAct(item, 'sent')} disabled={busy}>
              {busy ? <Loader2 size={18} className="animate-spin" /> : 'Sent'}
            </button>
            <button type="button" className="btn-secondary flex-1 py-3" onClick={() => setAsked(false)} disabled={busy}>
              Not yet
            </button>
          </div>
        </div>
      )}

      {!isOpen && (
        <p className="mt-3 text-xs text-[#5B6478]">
          {item.status === 'SENT' ? `Sent ${formatDate(item.sent_at)}` : `Stopped ${formatDate(item.stopped_at)}`}
          {item.acted_by_name && ` by ${item.acted_by_name}`}
          {item.acknowledged_at ? ' · recorded in the vault' : ''}
        </p>
      )}
    </li>
  );
};

const AdminOutreachPanel = ({ onSummary }) => {
  const { showToast } = useToast();
  const saved = useRef(readFilters());
  const [summary, setSummary] = useState(null);
  const [owner, setOwner] = useState(saved.current.owner || null); // null until we know who "me" is
  const [state, setState] = useState(saved.current.status || 'OPEN');
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState(null);
  const [undo, setUndo] = useState(null); // { item, label }
  const undoTimer = useRef(null);

  const loadSummary = useCallback(async () => {
    try {
      const res = await api.get('/outreach/summary/');
      setSummary(res.data);
      onSummary?.(res.data);
      return res.data;
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not load the outreach summary.'), 'error');
      return null;
    }
  }, [onSummary, showToast]);

  // First load: default to "Mine" when the signed-in admin is one of the senders
  useEffect(() => {
    loadSummary().then((data) => {
      setOwner((current) => {
        if (current === 'me' && !data?.me) return 'ALL'; // remembered "Mine" on an account that isn't a sender
        return current || (data?.me ? 'me' : 'ALL');
      });
    });
  }, [loadSummary]);

  const loadItems = useCallback(async () => {
    if (!owner) return;
    setLoading(true);
    try {
      const params = { status: state };
      if (owner !== 'ALL') params.owner = owner;
      const res = await api.get('/outreach/items/', { params });
      setItems(res.data.results || []);
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not load the messages.'), 'error');
    } finally {
      setLoading(false);
    }
  }, [owner, state, showToast]);

  useEffect(() => { loadItems(); }, [loadItems]);

  useEffect(() => {
    if (owner) saveFilters({ owner, status: state });
  }, [owner, state]);

  useEffect(() => () => clearTimeout(undoTimer.current), []);

  const act = async (item, action) => {
    setBusyId(item.id);
    try {
      await api.post(`/outreach/items/${item.id}/${action}/`);
      setItems((list) => list.filter((i) => i.id !== item.id));
      clearTimeout(undoTimer.current);
      setUndo({ item, label: action === 'sent' ? `Marked sent: ${item.company}` : `Stopped: ${item.company}` });
      undoTimer.current = setTimeout(() => setUndo(null), UNDO_SECONDS * 1000);
      loadSummary();
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not save that. Try again.'), 'error');
    } finally {
      setBusyId(null);
    }
  };

  const undoLast = async () => {
    if (!undo) return;
    const { item } = undo;
    clearTimeout(undoTimer.current);
    setUndo(null);
    try {
      await api.post(`/outreach/items/${item.id}/undo/`);
      await Promise.all([loadItems(), loadSummary()]);
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not undo.'), 'error');
    }
  };

  const saveNote = async (item, note) => {
    setBusyId(item.id);
    try {
      const res = await api.patch(`/outreach/items/${item.id}/`, { note });
      setItems((list) => list.map((i) => (i.id === item.id ? res.data : i)));
      return true;
    } catch (err) {
      showToast(getErrorMessage(err, 'Could not save the note.'), 'error');
      return false;
    } finally {
      setBusyId(null);
    }
  };

  const me = summary?.me;
  const sum = (counts, key) => (key && counts?.[key] != null
    ? counts[key]
    : Object.values(counts || {}).reduce((a, b) => a + b, 0));
  const headerOwner = owner === 'me' ? me : owner === 'ALL' ? null : owner;
  const openCount = sum(summary?.open, headerOwner);
  const sentToday = sum(summary?.sent_today, headerOwner);

  const ownerChips = [
    ...(me ? [['me', 'Mine']] : []),
    ...OWNERS,
    ['ALL', 'Everyone'],
  ];

  return (
    <section className="max-w-2xl">
      <div className="mb-4">
        <h2 className="font-heading font-bold text-xl">
          Outreach: {openCount} WhatsApp {openCount === 1 ? 'message' : 'messages'} to send
        </h2>
        <p className="text-sm text-[#5B6478] mt-0.5">Sent today: {sentToday}</p>
      </div>

      <p className="text-sm rounded-lg border-l-4 border-[#00AEEF] bg-white px-3 py-2 mb-5">
        Send from your own phone, about 7 a day. If someone replies STOP, tap “They said stop”. Pass replies to Azizi.
      </p>

      <div className="flex flex-wrap gap-2 mb-2" aria-label="Whose messages">
        {ownerChips.map(([key, label]) => (
          <Chip key={key} active={owner === key} onClick={() => setOwner(key)}>{label}</Chip>
        ))}
      </div>
      <div className="flex flex-wrap gap-2 mb-5" aria-label="Status">
        {STATUSES.map(([key, label]) => (
          <Chip key={key} active={state === key} onClick={() => setState(key)}>{label}</Chip>
        ))}
      </div>

      {loading ? (
        <div className="flex items-center gap-2 text-sm text-[#5B6478] py-10 justify-center">
          <Loader2 size={18} className="animate-spin" /> Loading messages…
        </div>
      ) : items.length === 0 ? (
        <div className="card p-8 text-center text-sm text-[#5B6478]">
          {state === 'OPEN' ? 'Nothing to send right now.' : state === 'SENT' ? 'Nothing sent yet.' : 'Nobody has said stop.'}
        </div>
      ) : (
        <ul className="space-y-4">
          {items.map((item) => (
            <OutreachCard key={item.id} item={item} onAct={act} onNote={saveNote} busy={busyId === item.id} />
          ))}
        </ul>
      )}

      {undo && (
        <div
          role="status"
          className="fixed inset-x-4 bottom-4 sm:left-auto sm:right-6 sm:bottom-6 sm:w-96 z-50 flex items-center justify-between gap-3 rounded-lg bg-[#0A1748] text-white px-4 py-3 shadow-xl"
        >
          <span className="text-sm truncate">{undo.label}</span>
          <button type="button" onClick={undoLast} className="flex items-center gap-1.5 text-sm font-semibold text-[#00AEEF] shrink-0 py-1">
            <Undo2 size={16} /> Undo
          </button>
        </div>
      )}
    </section>
  );
};

export default AdminOutreachPanel;
