// UniPact's packages and the lists admins can change (Admin hub: Packages and prices, Settings).
import { useEffect, useState } from 'react';
import api from '../api/client';
import { MALAYSIAN_BANKS, MALAYSIAN_UNIVERSITIES } from './constants';
import { formatMoney } from './format';

// Shown until the lists arrive, and if they can't be loaded, so a form is never left without choices.
// The defaults themselves live in the API (catalog/site_settings.py).
const FALLBACK = {
  universities: MALAYSIAN_UNIVERSITIES,
  platforms: ['TikTok', 'Instagram Reels', 'YouTube Shorts', 'LinkedIn', 'Xiaohongshu'],
  software_types: ['Landing Page / Website', 'ERP', 'HRMS', 'CRM', 'Other Automation Tool'],
  skills: [],
  free_revisions: 2,
  chat_days: 30,
  min_budget: 100,
  banks: MALAYSIAN_BANKS,
  weekly_hours: ['1-5', '6-10', '11-15', '16+'],
  max_study_year: 5,
};

// The last answer is remembered on this device, so a returning visitor sees today's wording at once
// instead of the originals changing under their eyes. It is always asked for again.
const REMEMBERED = 'unipact.options';
const remembered = () => {
  try {
    return JSON.parse(window.localStorage.getItem(REMEMBERED)) || {};
  } catch {
    return {};
  }
};
const remember = (options) => {
  try {
    window.localStorage.setItem(REMEMBERED, JSON.stringify(options));
  } catch {
    // Private windows can refuse storage; the originals show first instead
  }
};

let loaded = null;
let request = null;

// Called after an admin saves Settings, so the forms in the same tab pick up the new lists
export const forgetOptions = () => { loaded = null; request = null; };

export const useOptions = () => {
  const [options, setOptions] = useState(() => loaded || { ...FALLBACK, ...remembered() });
  useEffect(() => {
    if (loaded) return undefined;
    let cancelled = false;
    request = request || api.get('/catalog/options/').then((res) => { loaded = { ...FALLBACK, ...res.data }; remember(res.data); return loaded; });
    request.then((data) => { if (!cancelled) setOptions(data); }).catch(() => { request = null; });
    return () => { cancelled = true; };
  }, []);
  return options;
};

const NUMBER_WORDS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
// Puts today's project rules into the home page's wording: {rounds} -> "two rounds", {chat} -> "30 days"
export const withRules = (text, { free_revisions: rounds, chat_days: days }) => {
  const said = `${NUMBER_WORDS[rounds] || rounds} rounds`;
  return text.replaceAll('{rounds}', said).replaceAll('{Rounds}', said[0].toUpperCase() + said.slice(1)).replaceAll('{chat}', `${days} ${days === 1 ? 'day' : 'days'}`);
};

// "Design: 40%" lines from the admin settings, as a quotation's milestones
export const parseMilestones = (list) => list.map((line) => {
  const at = line.lastIndexOf(':');
  return { title: line.slice(0, at).trim(), percentage: line.slice(at + 1).replace('%', '').trim() };
});

const UNIT_SUFFIX = { JOB: '', HOUR: ' / hour', MONTH: ' / month' };
const UNIT_NAME = { JOB: 'Quantity', HOUR: 'Hours', MONTH: 'Months' };
export const unitName = (unit) => UNIT_NAME[unit] || 'Quantity';

export const lines = (text) => (text || '').split('\n').map((l) => l.trim()).filter(Boolean);

export const moneyRange = ([low, high]) => (Number(low) === Number(high) ? formatMoney(low) : `${formatMoney(low)} – ${formatMoney(high)}`);

// Admins are sent both sides of a price, clients only theirs
export const clientSide = (pkg) => (pkg.price ? pkg.price.client || pkg.price : null);

export const priceLabel = (pkg, pair = clientSide(pkg)) => {
  if (!pair) return 'Price on request';
  if (pkg.unit === 'PERCENT') return `+${Number(pair[0])}${Number(pair[0]) === Number(pair[1]) ? '' : `–${Number(pair[1])}`}%`;
  return moneyRange(pair) + UNIT_SUFFIX[pkg.unit];
};

// A project's price as its client sees it. Until a quotation is accepted, packages priced as a range show one.
export const projectPrice = (campaign) => {
  const chosen = campaign.package_lines || [];
  if ((campaign.quotations || []).some((q) => q.status !== 'DRAFT') || chosen.some((l) => l.on_request)) return formatMoney(campaign.budget);
  const low = chosen.reduce((sum, l) => sum + Number(l.quantity) * Number(l.client_price_min), 0);
  return chosen.length > 0 && low < Number(campaign.budget) - 0.005 ? moneyRange([low, campaign.budget]) : formatMoney(campaign.budget);
};

// The total for what's chosen, as [low, high]. Only a preview: the API works out the price that is saved.
export const estimate = (packages, selected, side = clientSide) => {
  const chosen = packages.filter((p) => selected[p.id] !== undefined);
  let total = [0, 0];
  chosen.filter((p) => p.unit !== 'PERCENT').forEach((p) => {
    const pair = side(p);
    if (pair) total = total.map((t, i) => t + Number(pair[i]) * (Number(selected[p.id]) || 0));
  });
  chosen.filter((p) => p.unit === 'PERCENT').forEach((p) => {
    const pair = side(p);
    if (pair) total = total.map((t, i) => t * (1 + Number(pair[i]) / 100));
  });
  return total;
};

// What the API needs to post a project from packages
export const packagePayload = (packages, { selected, answers }) => ({
  packages: Object.entries(selected).map(([id, quantity]) => ({ id: Number(id), quantity })),
  answers: questionsFor(packages, selected)
    .filter((question) => (answers[question] || '').trim())
    .map((question) => ({ question, answer: answers[question].trim() })),
});

export const questionsFor = (packages, selected) => [
  ...new Set(packages.filter((p) => selected[p.id] !== undefined).flatMap((p) => lines(p.questions))),
];

export const hasMainPackage = (packages, selected) => packages.some((p) => !p.is_addon && selected[p.id] !== undefined);
export const isOnRequest = (packages, selected) => packages.some((p) => selected[p.id] !== undefined && !p.price);
