/**
 * @typedef {'walk-in' | 'interviewing' | 'final-review' | 'selected' | 'rejected'} Stage
 */

/**
 * @typedef {'Collections' | 'Customer Support' | 'vKYC' | 'Tele-Sales' | 'Miscellaneous'} Dept
 */

/**
 * @typedef {Object} Candidate
 * @property {string} id
 * @property {string} name
 * @property {string} phone
 * @property {string} position
 * @property {Dept} dept
 * @property {Stage} stage
 * @property {string} experience
 * @property {number} expectedSalary
 * @property {string} date
 * @property {number | null} rating
 * @property {string} resumeFile
 * @property {number} resumePages
 * @property {string} referrer
 * @property {string[]} languages
 */

/**
 * @typedef {Object} SignOffState
 * @property {'pending' | 'signed'} interviewer
 * @property {'pending' | 'approved'} hr
 * @property {'pending' | 'approved'} management
 * @property {string} [interviewerAt]
 */

/**
 * @typedef {Object} Evaluation
 * @property {string} [candidateId]
 */

/**
 * @typedef {Object} NewJoiner
 * @property {string} id
 * @property {string} name
 * @property {Dept} dept
 * @property {string} role
 * @property {string} joiningDate
 * @property {number} kycDone
 * @property {number} assetsDone
 * @property {boolean} deptAssigned
 */

/**
 * @typedef {Object} ExitCase
 * @property {string} id
 * @property {string} name
 * @property {Dept} dept
 * @property {string} role
 * @property {string} lastDay
 * @property {boolean} itClearance
 * @property {boolean} financeSettlement
 * @property {boolean} managerHandover
 */

/** Special candidate id meaning "open a blank Evaluation Sheet for a new walk-in". */
export const NEW_WALKIN_ID = 'new';

export const STAGES = [
  { id: 'walk-in', label: 'Walk-In' },
  { id: 'interviewing', label: 'Interviewing' },
  { id: 'final-review', label: 'Final Review' },
  { id: 'selected', label: 'Selected' },
  { id: 'rejected', label: 'Rejected' },
];

export const LANGUAGES = ['English', 'Hindi', 'Kannada', 'Tamil', 'Telugu', 'Marathi', 'Malayalam', 'Bengali'];

/** Highest monthly salary the system accepts (same limit as the server) */
export const MAX_MONTHLY_SALARY = 10_000_000;

export const inr = (n) =>
  n === null || n === undefined || n === '' ? '—' : '₹' + Number(n).toLocaleString('en-IN');

export const ratingTone = (r) => {
  if (!r) return 'bg-slate-100 text-slate-500';
  if (r >= 4) return 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200';
  if (r === 3) return 'bg-amber-50 text-amber-700 ring-1 ring-amber-200';
  return 'bg-rose-50 text-rose-700 ring-1 ring-rose-200';
};

export const stageTone = {
  'walk-in': 'bg-sky-50 text-sky-700 ring-1 ring-sky-200',
  interviewing: 'bg-violet-50 text-violet-700 ring-1 ring-violet-200',
  'final-review': 'bg-amber-50 text-amber-700 ring-1 ring-amber-200',
  selected: 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200',
  rejected: 'bg-rose-50 text-rose-700 ring-1 ring-rose-200',
};
