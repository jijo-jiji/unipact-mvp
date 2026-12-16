import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Briefcase, CornerDownLeft, Search, UserRound, X } from 'lucide-react';
import api from '../api/client';
import { useDebounced } from '../hooks/useDebounced';
import { ADMIN_SECTIONS } from '../utils/adminSections';

const ROLE_LABEL = { STUDENT: 'Student', COMPANY: 'Client', CLUB: 'Sponsorship club' };
const MAX = 6;
const MIN_QUERY = 2;

const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad|iPod/.test(navigator.userAgent);
const SHORTCUT = isMac ? '⌘K' : 'Ctrl K';

// Opens the search: looks like a search box in the hub's header, with its keyboard shortcut
export const AdminSearchButton = ({ onClick }) => (
  <button
    type="button"
    onClick={onClick}
    aria-keyshortcuts="Control+K Meta+K"
    className="h-10 flex-1 sm:flex-none sm:w-72 flex items-center gap-2 px-3 rounded-lg bg-white border border-[rgba(10,23,72,0.15)] text-sm text-[#5B6478] transition-colors hover:border-[#00AEEF] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#00AEEF]"
  >
    <Search size={15} className="shrink-0" aria-hidden="true" />
    <span className="flex-1 text-left truncate">Search people and projects</span>
    <kbd className="hidden sm:inline-block font-body text-[11px] font-semibold px-1.5 py-0.5 rounded border border-[rgba(10,23,72,0.15)] bg-[#F5F7FC]">{SHORTCUT}</kbd>
  </button>
);

// Search across the hub (Ctrl+K, or ⌘K on a Mac): people by name or email, projects by title, client or
// student, and the hub's own sections. Arrow keys move, Enter opens. Projects are loaded once when it opens;
// people are asked of the server as you type.
const AdminSearch = ({ onClose, onSection, onPerson, onProject }) => {
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const [people, setPeople] = useState({ q: '', list: [] });
  const [projects, setProjects] = useState(null);
  const inputRef = useRef(null);
  const q = query.trim().toLowerCase();
  const debounced = useDebounced(q, 250);

  useEffect(() => {
    // Focus goes back where it was (e.g. the search button) when the search closes
    const opener = document.activeElement;
    inputRef.current?.focus();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', onKey);
      opener?.focus?.();
    };
  }, [onClose]);

  useEffect(() => {
    let alive = true;
    api.get('/campaigns/')
      .then((res) => alive && setProjects(res.data.results || res.data || []))
      .catch(() => alive && setProjects([]));
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (debounced.length < MIN_QUERY) return undefined;
    let alive = true;
    api.get('/users/admin/entities/', { params: { search: debounced } })
      .then((res) => alive && setPeople({ q: debounced, list: (res.data.results || []).slice(0, MAX) }))
      .catch(() => alive && setPeople({ q: debounced, list: [] }));
    return () => {
      alive = false;
    };
  }, [debounced]);

  const searching = q.length >= MIN_QUERY;
  const peopleReady = searching && people.q === q;

  const groups = [];
  if (searching) {
    groups.push({
      id: 'people',
      label: 'People',
      pending: !peopleReady,
      items: (peopleReady ? people.list : []).map((p) => ({
        key: `person-${p.id}`,
        icon: UserRound,
        label: p.entity_name,
        sub: [ROLE_LABEL[p.role], p.email].filter(Boolean).join(' · '),
        run: () => onPerson(p.id),
      })),
    });
    const matching = (projects || []).filter((p) =>
      [p.title, p.company_name, ...(p.assigned_students_details || []).map((s) => s.full_name)]
        .filter(Boolean).join(' ').toLowerCase().includes(q));
    groups.push({
      id: 'projects',
      label: 'Projects',
      pending: projects === null,
      items: matching.slice(0, MAX).map((p) => ({
        key: `project-${p.id}`,
        icon: Briefcase,
        label: p.title,
        sub: [p.company_name, p.status.replace('_', ' ').toLowerCase()].filter(Boolean).join(' · '),
        run: () => onProject(p),
      })),
    });
  }
  // With nothing typed, every section; otherwise those whose name or description mentions it ("invoice" finds Documents)
  const sections = ADMIN_SECTIONS.filter((s) => !q || `${s.label} ${s.group || ''} ${s.description}`.toLowerCase().includes(q));
  groups.push({
    id: 'sections',
    label: q ? 'Sections' : 'Go to',
    items: sections.map((s) => ({
      key: `section-${s.slug || 'overview'}`,
      icon: s.icon,
      label: s.label,
      sub: s.group || 'Admin hub',
      run: () => onSection(s.slug),
    })),
  });

  const items = groups.flatMap((g) => g.items);
  const current = Math.min(active, items.length - 1);
  const optionId = (item) => `admin-search-${item.key}`;

  const choose = (item) => {
    onClose();
    item.run();
  };

  const move = (step) => {
    if (!items.length) return;
    const next = (current + step + items.length) % items.length;
    setActive(next);
    document.getElementById(optionId(items[next]))?.scrollIntoView({ block: 'nearest' });
  };

  const onKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      move(1);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      move(-1);
    } else if (e.key === 'Enter' && items[current]) {
      e.preventDefault();
      choose(items[current]);
    }
  };

  const nothing = searching && peopleReady && projects !== null && items.length === 0;

  return createPortal(
    <div
      className="fixed inset-0 z-50 bg-[#0A1748]/50 backdrop-blur-sm flex items-start justify-center p-4 pt-[8vh] sm:pt-[12vh] animate-fade-in"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div role="dialog" aria-modal="true" aria-label="Search the admin hub" className="card w-full max-w-xl overflow-hidden shadow-2xl">
        <div className="flex items-center gap-3 px-4 border-b border-[rgba(10,23,72,0.08)]">
          <Search size={18} className="shrink-0 text-[#5B6478]" aria-hidden="true" />
          <input
            ref={inputRef}
            type="text"
            role="combobox"
            aria-expanded="true"
            aria-controls="admin-search-results"
            aria-autocomplete="list"
            aria-activedescendant={items[current] ? optionId(items[current]) : undefined}
            aria-label="Search people, projects and sections"
            placeholder="Search people, projects and sections"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActive(0);
            }}
            onKeyDown={onKeyDown}
            className="flex-1 min-w-0 h-14 bg-transparent text-base text-[#0A1748] placeholder:text-[#5B6478] focus:outline-none"
          />
          <button type="button" onClick={onClose} aria-label="Close search" className="p-2 -mr-2 rounded-md text-[#5B6478] hover:text-[#0A1748] hover:bg-[#F5F7FC]">
            <X size={18} />
          </button>
        </div>

        <div id="admin-search-results" role="listbox" aria-label="Results" className="max-h-[60vh] overflow-y-auto p-2">
          {groups.map((group) => (
            (group.items.length > 0 || group.pending) && (
              <div key={group.id} role="group" aria-labelledby={`admin-search-group-${group.id}`} className="pb-1">
                <div id={`admin-search-group-${group.id}`} className="px-3 pt-2 pb-1 text-[11px] font-semibold uppercase tracking-wider text-[#5B6478]">
                  {group.label}
                </div>
                {group.pending && group.items.length === 0 && <div className="px-3 py-2 text-sm text-[#5B6478]">Searching…</div>}
                {group.items.map((item) => {
                  const i = items.indexOf(item);
                  const Icon = item.icon;
                  const selected = i === current;
                  return (
                    <div
                      key={item.key}
                      id={optionId(item)}
                      role="option"
                      aria-selected={selected}
                      onMouseMove={() => setActive(i)}
                      onClick={() => choose(item)}
                      className={`flex items-center gap-3 px-3 py-2.5 rounded-lg cursor-pointer ${selected ? 'bg-[#F5F7FC]' : ''}`}
                    >
                      <span className="w-8 h-8 rounded-lg bg-[#00AEEF]/10 text-[#00729F] flex items-center justify-center shrink-0" aria-hidden="true">
                        <Icon size={16} />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-sm font-semibold text-[#0A1748] truncate">{item.label}</span>
                        <span className="block text-xs text-[#5B6478] truncate">{item.sub}</span>
                      </span>
                      {selected && <CornerDownLeft size={14} className="shrink-0 text-[#5B6478]" aria-hidden="true" />}
                    </div>
                  );
                })}
              </div>
            )
          ))}
          {nothing && <p className="px-3 py-6 text-center text-sm text-[#5B6478]">Nothing matches “{query.trim()}”.</p>}
          {!searching && q.length > 0 && <p className="px-3 pb-2 text-xs text-[#5B6478]">Type at least {MIN_QUERY} letters to search people and projects.</p>}
        </div>

        <div className="hidden sm:flex items-center gap-4 px-4 py-2.5 border-t border-[rgba(10,23,72,0.08)] bg-[#F5F7FC] text-xs text-[#5B6478]">
          <span><kbd className="font-body font-semibold">↑ ↓</kbd> to move</span>
          <span><kbd className="font-body font-semibold">Enter</kbd> to open</span>
          <span><kbd className="font-body font-semibold">Esc</kbd> to close</span>
        </div>
      </div>
    </div>,
    document.body,
  );
};

export default AdminSearch;
