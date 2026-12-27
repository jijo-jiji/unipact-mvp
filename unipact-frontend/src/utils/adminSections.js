import {
  Activity, Award, BookOpen, Briefcase, CreditCard, FileText, Globe, GraduationCap, HeartHandshake, Mail, Megaphone, MessageSquare,
  Package, Settings, Sparkles, Users,
} from 'lucide-react';

// The admin hub's sections, grouped by job in its sidebar. Each has its own address, /admin/<slug>, so a
// refresh or the back button keeps your place and a link can be sent to another admin (/admin/outreach is
// bookmarked on the co-founders' phones). `tab` is the part of AdminDashboard that shows it.
export const ADMIN_GROUPS = ['People', 'Projects', 'Money', 'Growth and impact', 'Setup'];

export const ADMIN_SECTIONS = [
  {
    slug: '', tab: 'dashboard', label: 'Overview', icon: Activity, group: null,
    title: 'Operations hub', description: 'Verify new accounts, manage users and match students to client projects.',
  },
  {
    slug: 'students', tab: 'entities', role: 'STUDENT', label: 'Students', icon: GraduationCap, group: 'People',
    description: 'Every student account: find someone, open their details, block or unblock them.',
  },
  {
    slug: 'clients', tab: 'entities', role: 'COMPANY', label: 'Clients', icon: Briefcase, group: 'People',
    description: 'Companies, NGOs, student clubs and individuals who post projects.',
  },
  {
    // The postponed club sponsorship accounts (SRS v2.2.1); clubs hiring students are clients above
    slug: 'clubs', tab: 'entities', role: 'CLUB', label: 'Sponsorship clubs', icon: Users, group: 'People',
    description: 'Club accounts from the sponsorship programme.',
  },
  {
    slug: 'projects', tab: 'matchmaking', label: 'Projects and matching', icon: Sparkles, group: 'Projects',
    description: 'Match students to client projects, send quotations and follow each project’s escrow.',
  },
  {
    slug: 'messages', tab: 'messages', label: 'Messages', icon: MessageSquare, group: 'Projects',
    description: 'Each project’s conversation with its client and student team.',
  },
  {
    slug: 'payouts', tab: 'payouts', label: 'Payouts', icon: CreditCard, group: 'Money',
    description: 'Pay students their share of approved milestones by bank transfer.',
  },
  {
    slug: 'documents', tab: 'documents', label: 'Documents', icon: FileText, group: 'Money',
    description: 'Write quotations, invoices, receipts and the company’s other documents.',
  },
  {
    slug: 'outreach', tab: 'outreach', label: 'Outreach', icon: Megaphone, group: 'Growth and impact',
    description: 'WhatsApp messages from the vault, for each co-founder to send.',
  },
  {
    slug: 'impact', tab: 'impact', label: 'Impact', icon: HeartHandshake, group: 'Growth and impact',
    description: 'The front page’s impact counter, workshops and B40 students, and each student’s verified impact ledger.',
    // Two parts on one page, each with its own address: /admin/impact and /admin/impact/ledgers
    views: [
      { slug: '', tab: 'impact', label: 'Impact counter', icon: HeartHandshake },
      { slug: 'ledgers', tab: 'ledgers', label: 'Impact ledgers', icon: Award },
    ],
  },
  {
    slug: 'learning', tab: 'learning', label: 'Learning', icon: BookOpen, group: 'Growth and impact',
    description: 'Workshop modules and exercises for students.',
  },
  {
    slug: 'packages', tab: 'packages', label: 'Packages and prices', icon: Package, group: 'Setup',
    description: 'What UniPact sells, and what the client pays and the talent gets for each.',
  },
  {
    slug: 'website', tab: 'website', label: 'Website text', icon: Globe, group: 'Setup',
    description: 'The words on the home page and the answers to common questions.',
  },
  {
    slug: 'emails', tab: 'emails', label: 'Emails', icon: Mail, group: 'Setup',
    description: 'The words in the emails UniPact sends by itself, and when reminders go out.',
  },
  {
    slug: 'settings', tab: 'settings', label: 'Company settings', icon: Settings, group: 'Setup',
    description: 'UniPact’s percentage, company and bank details, project rules, and the lists on the forms.',
  },
];

export const adminPath = (slug = '', view = '') => ['/admin', slug, view].filter(Boolean).join('/');

export const findAdminSection = (slug = '') => ADMIN_SECTIONS.find((s) => s.slug === slug);

// The People section that lists accounts of this role
export const adminSectionForRole = (role) => ADMIN_SECTIONS.find((s) => s.role === role);
