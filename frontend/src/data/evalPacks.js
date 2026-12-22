/**
 * Interview / walk-in packs by business unit.
 * Same DB fields & flow; different labels, prompts, and skill chips for Ops vs Tech.
 */
import { OPERATIONS, TECH } from './businessUnit';
import { LANGUAGES } from './types';

export const TECH_SKILLS = [
  'Java',
  'Python',
  'JavaScript',
  'TypeScript',
  'HTML',
  'CSS',
  'React',
  'Node.js',
  'SQL',
  'C#',
  'C++',
  'Go',
  'PHP',
  'Kotlin',
  'Swift',
  'Other',
];

const OTHER_PREFIX = 'Other:';

/** Split stored languages/skills into chip selections + free-text Other. */
export function parseSkillList(stored) {
  const list = Array.isArray(stored) ? stored : [];
  const selected = [];
  let otherText = '';
  for (const item of list) {
    const raw = String(item || '').trim();
    if (!raw) continue;
    if (raw.toLowerCase().startsWith('other:')) {
      if (!selected.includes('Other')) selected.push('Other');
      otherText = raw.slice(OTHER_PREFIX.length).trim();
    } else if (raw.toLowerCase() === 'other') {
      if (!selected.includes('Other')) selected.push('Other');
    } else {
      selected.push(raw);
    }
  }
  return { selected, otherText };
}

/** Build the array saved on the candidate (Other becomes "Other: …"). */
export function serializeSkillList(selected, otherText) {
  const out = [];
  for (const item of selected || []) {
    if (item === 'Other') continue;
    if (item && !out.includes(item)) out.push(item);
  }
  if ((selected || []).includes('Other')) {
    const extra = String(otherText || '').trim();
    out.push(extra ? `${OTHER_PREFIX} ${extra}` : 'Other');
  }
  return out;
}

const OPS_ROUND = {
  key: OPERATIONS,
  label: 'Operations',
  skills: {
    label: 'Languages Known',
    hint: 'Select all that apply',
    options: LANGUAGES,
    allowOther: false,
  },
  experience: {
    label: 'Experience',
    hint: 'Years & relevant domain summary',
    placeholder: 'e.g. 3 years in banking back-office…',
  },
  review: {
    label: 'Review of the Candidate',
    hint: 'How strongly they answered, communication, strengths, red flags',
    placeholder: 'Communication, depth of answers, roleplay performance…',
  },
  overallFeedback: {
    label: 'Overall Feedback',
    placeholder: 'Hiring recommendation, band fit…',
  },
  remarks: {
    label: 'Remarks',
    placeholder: 'Operational remarks…',
  },
  note: {
    label: 'Note (If Any)',
    placeholder: 'Anything exceptional to flag…',
  },
};

const TECH_ROUND = {
  key: TECH,
  label: 'Tech',
  skills: {
    label: 'Tech languages & skills',
    hint: 'Select all that apply — use Other for anything missing',
    options: TECH_SKILLS,
    allowOther: true,
    otherPlaceholder: 'e.g. Rust, Flutter, AWS, Docker…',
  },
  experience: {
    label: 'Technical experience',
    hint: 'Years, stack, and domains worked',
    placeholder: 'e.g. 4 years — React/Node, payments APIs…',
  },
  review: {
    label: 'Technical assessment',
    hint: 'Coding/system-design depth, problem-solving, clarity of thought',
    placeholder: 'DSA / system design / debugging quality, communication of trade-offs…',
  },
  overallFeedback: {
    label: 'Overall engineering feedback',
    placeholder: 'Level fit (SDE-1/2/3), strengths, gaps, hire recommendation…',
  },
  remarks: {
    label: 'Stack & role remarks',
    placeholder: 'Languages, frameworks, domain (backend/frontend/devops)…',
  },
  note: {
    label: 'Note (If Any)',
    placeholder: 'Take-home, pair-programming notes, or flags…',
  },
};

export const EVAL_PACKS = {
  [OPERATIONS]: OPS_ROUND,
  [TECH]: TECH_ROUND,
};

export function evalPackFor(businessUnit) {
  const key = String(businessUnit || OPERATIONS).toLowerCase();
  return EVAL_PACKS[key] || OPS_ROUND;
}
