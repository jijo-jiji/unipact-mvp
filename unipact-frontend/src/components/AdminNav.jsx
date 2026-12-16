import React, { useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { ChevronDown } from 'lucide-react';
import { ADMIN_GROUPS, ADMIN_SECTIONS, adminPath } from '../utils/adminSections';

const BADGE_TONES = {
  warning: 'bg-amber-50 border-amber-200 text-amber-800',
  accent: 'bg-[#00AEEF] border-transparent text-[#0A1748]',
  success: 'bg-emerald-50 border-emerald-200 text-emerald-800',
};

// The sections, under their group names. `badges` maps a section's slug to { count, tone, label }, e.g. the
// accounts waiting on the Overview or unread messages.
const SectionLinks = ({ badges, onNavigate, columns = false }) => (
  <div className={columns ? 'grid sm:grid-cols-2 gap-x-6 gap-y-5' : 'space-y-6'}>
    {[null, ...ADMIN_GROUPS].map((group) => (
      // In two columns, the Overview gets a row of its own above the groups
      <div key={group || 'top'} className={columns && !group ? 'sm:col-span-2' : undefined}>
        {group && <p className="px-3 mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#5B6478]">{group}</p>}
        <ul className="space-y-0.5">
          {ADMIN_SECTIONS.filter((s) => s.group === group).map((s) => {
            const Icon = s.icon;
            const badge = badges[s.slug];
            return (
              <li key={s.slug}>
                <NavLink
                  to={adminPath(s.slug)}
                  // Overview (/admin) is only current on /admin itself; Impact stays current on /admin/impact/ledgers
                  end={!s.slug}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    `relative flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#00AEEF] ${
                      isActive ? 'bg-white text-[#0A1748] shadow-[0_1px_3px_rgba(10,23,72,0.10)]' : 'text-[#5B6478] hover:bg-white/70 hover:text-[#0A1748]'
                    }`
                  }
                >
                  {({ isActive }) => (
                    <>
                      <span className={`absolute left-0 top-2 bottom-2 w-[3px] rounded-full ${isActive ? 'bg-[#00AEEF]' : 'bg-transparent'}`} aria-hidden="true" />
                      <Icon size={16} className={`shrink-0 ${isActive ? 'text-[#00AEEF]' : ''}`} aria-hidden="true" />
                      <span className="truncate">{s.label}</span>
                      {badge?.count > 0 && (
                        <span className={`ml-auto badge px-1.5 py-0 ${BADGE_TONES[badge.tone]}`}>
                          {badge.count}
                          <span className="sr-only"> {badge.label}</span>
                        </span>
                      )}
                    </>
                  )}
                </NavLink>
              </li>
            );
          })}
        </ul>
      </div>
    ))}
  </div>
);

// Wide screens (1180px and up, where the Overview's four figures still fit beside it): the sections down
// the left of the hub, staying in view while the page scrolls
export const AdminSidebar = ({ badges }) => (
  <nav aria-label="Admin sections" className="hidden min-[1180px]:block sticky top-[100px] self-start max-h-[calc(100vh-120px)] overflow-y-auto pb-4 -ml-1 pl-1">
    <SectionLinks badges={badges} />
  </nav>
);

// Narrower screens: the current section as a button that opens the same list, so nothing scrolls sideways
export const AdminSectionMenu = ({ section, badges }) => {
  const { pathname } = useLocation();
  // The page it was opened on: going to another section closes it
  const [openAt, setOpenAt] = useState(null);
  const open = openAt === pathname;
  const Icon = section.icon;
  // Things waiting in other sections, shown on the closed button so they aren't hidden behind it
  const waiting = Object.entries(badges).reduce((sum, [slug, b]) => sum + (slug !== section.slug && b?.tone !== 'success' ? b?.count || 0 : 0), 0);

  return (
    <nav aria-label="Admin sections" className="min-[1180px]:hidden mb-6">
      <button
        type="button"
        onClick={() => setOpenAt(open ? null : pathname)}
        aria-expanded={open}
        aria-controls="admin-section-menu"
        className="w-full flex items-center gap-3 px-4 py-3 rounded-xl bg-white border border-[rgba(10,23,72,0.12)] text-left shadow-[0_1px_3px_rgba(10,23,72,0.06)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#00AEEF]"
      >
        <Icon size={18} className="shrink-0 text-[#00AEEF]" aria-hidden="true" />
        <span className="flex-1 min-w-0">
          <span className="block text-[11px] font-semibold uppercase tracking-wider text-[#5B6478]">Admin hub</span>
          <span className="block font-semibold text-[#0A1748] truncate">{section.label}</span>
        </span>
        {!open && waiting > 0 && (
          <span className="badge px-1.5 py-0 bg-amber-50 border-amber-200 text-amber-800">
            {waiting}<span className="sr-only"> waiting in other sections</span>
          </span>
        )}
        <span className="text-sm font-semibold text-[#00729F]">{open ? 'Close' : 'All sections'}</span>
        <ChevronDown size={18} className={`shrink-0 text-[#5B6478] transition-transform ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
      </button>
      {open && (
        <div id="admin-section-menu" className="mt-2 card p-4 animate-fade-in">
          <SectionLinks badges={badges} columns onNavigate={() => setOpenAt(null)} />
        </div>
      )}
    </nav>
  );
};
