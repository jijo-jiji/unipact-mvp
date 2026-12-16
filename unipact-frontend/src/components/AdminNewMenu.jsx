import React, { useEffect, useRef, useState } from 'react';
import { Briefcase, CalendarPlus, ChevronDown, FileText, FolderPlus, GraduationCap, Plus, ShieldCheck } from 'lucide-react';

// "New" in the hub's header: every way to add something, from any section. Accounts and a client's
// project open their forms here; a document or a workshop opens the section where they're written.
const AdminNewMenu = ({ onAccount, onProject, onDocument, onWorkshop }) => {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);
  const buttonRef = useRef(null);
  const itemsRef = useRef([]);

  const items = [
    { label: 'Student account', hint: 'Set up a student; they get an email to choose a password', icon: GraduationCap, run: () => onAccount('STUDENT') },
    { label: 'Client account', hint: 'A company, NGO, student club or individual', icon: Briefcase, run: () => onAccount('COMPANY') },
    { label: 'Team member', hint: 'Another admin, with full access to the hub', icon: ShieldCheck, run: () => onAccount('ADMIN') },
    { label: 'Project for a client', hint: 'Post a project on a client’s behalf', icon: FolderPlus, run: onProject },
    { label: 'Document', hint: 'Quotation, invoice, receipt and more', icon: FileText, run: onDocument },
    { label: 'Workshop', hint: 'Record one for the impact counter', icon: CalendarPlus, run: onWorkshop },
  ];

  // Open: focus the first choice, and close on a click anywhere else
  useEffect(() => {
    if (!open) return undefined;
    itemsRef.current[0]?.focus();
    const onPointer = (e) => {
      if (!wrapRef.current?.contains(e.target)) setOpen(false);
    };
    document.addEventListener('mousedown', onPointer);
    return () => document.removeEventListener('mousedown', onPointer);
  }, [open]);

  const close = () => {
    setOpen(false);
    buttonRef.current?.focus();
  };

  const onMenuKey = (e) => {
    const list = itemsRef.current.filter(Boolean);
    const at = list.indexOf(document.activeElement);
    const focus = (i) => list[(i + list.length) % list.length]?.focus();
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      focus(at + 1);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      focus(at - 1);
    } else if (e.key === 'Home') {
      e.preventDefault();
      focus(0);
    } else if (e.key === 'End') {
      e.preventDefault();
      focus(list.length - 1);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      close();
    } else if (e.key === 'Tab') {
      setOpen(false);
    }
  };

  return (
    <div ref={wrapRef} className="relative shrink-0">
      <button
        ref={buttonRef}
        type="button"
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' && !open) {
            e.preventDefault();
            setOpen(true);
          }
        }}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls="admin-new-menu"
        className="btn-primary h-10"
      >
        <Plus size={16} /> New <ChevronDown size={15} className={`transition-transform ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
      </button>
      {open && (
        <div
          id="admin-new-menu"
          role="menu"
          aria-label="Add something new"
          onKeyDown={onMenuKey}
          className="absolute right-0 top-full mt-2 z-40 w-[min(20rem,calc(100vw-2rem))] card p-1.5 shadow-xl animate-fade-in"
        >
          {items.map((item, i) => {
            const Icon = item.icon;
            return (
              <button
                key={item.label}
                ref={(el) => {
                  itemsRef.current[i] = el;
                }}
                type="button"
                role="menuitem"
                tabIndex={-1}
                onClick={() => {
                  setOpen(false);
                  item.run();
                }}
                className="w-full flex items-start gap-3 px-3 py-2.5 rounded-lg text-left hover:bg-[#F5F7FC] focus:bg-[#F5F7FC] focus:outline-none"
              >
                <Icon size={16} className="mt-0.5 shrink-0 text-[#00AEEF]" aria-hidden="true" />
                <span className="min-w-0">
                  <span className="block text-sm font-semibold text-[#0A1748]">{item.label}</span>
                  <span className="block text-xs text-[#5B6478]">{item.hint}</span>
                </span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default AdminNewMenu;
