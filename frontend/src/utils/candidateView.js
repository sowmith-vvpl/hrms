/**
 * Turns a candidate record from the API into the shape the Recruitment screens display.
 * Keeping this in one place means the pipeline, the drawer and the header search all agree.
 */

const DATE_FORMAT = { day: '2-digit', month: 'short', year: '2-digit' };
const DATE_TIME_FORMAT = { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' };

export function formatDate(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString('en-IN', DATE_FORMAT).replace(/ /g, '-');
}

export function formatDateTime(value) {
  if (!value) return '—';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleString('en-IN', DATE_TIME_FORMAT);
}

export function initials(name) {
  return (name || '?')
    .split(' ')
    .filter(Boolean)
    .map((w) => w[0])
    .slice(0, 2)
    .join('')
    .toUpperCase();
}

const latestWith = (rounds, key) => {
  for (let i = rounds.length - 1; i >= 0; i -= 1) {
    const v = rounds[i][key];
    if (v !== null && v !== undefined && v !== '') return v;
  }
  return null;
};

/** @param {object} c candidate as returned by /api/recruitment/candidates */
export function toCandidateView(c) {
  const rounds = Array.isArray(c.evaluations)
    ? [...c.evaluations].sort((a, b) => a.round_number - b.round_number)
    : [];
  return {
    id: c.id,
    referenceNo: c.reference_no,
    name: c.full_name,
    phone: c.phone,
    position: c.position || '',
    dept: c.department || '',
    stage: c.stage,
    rejectionReason: c.rejection_reason || '',
    experience: latestWith(rounds, 'experience') || '',
    expectedSalary: c.expected_salary,
    previousSalary: c.previous_salary,
    reasonForLeaving: c.reason_for_leaving || '',
    date: formatDate(c.created_at),
    createdBy: c.created_by_name || '',
    rating: latestWith(rounds, 'rating'),
    resumeFile: c.resume_file || '',
    hasResume: !!c.has_resume,
    referrer: c.referrer || '',
    languages: Array.isArray(c.languages) ? c.languages : [],
    joiningDate: c.joining_date || '',
    assignedToName: c.assigned_to_name || '',
    currentRound: c.current_round ?? null,
    access: c.access || {},
    rounds,
  };
}

/**
 * Open a candidate's resume in a new tab. The file sits behind the login, so it is fetched with
 * the session and shown from a temporary local URL. The tab is opened first so pop-up blockers allow it.
 */
export async function openResume(recruitmentAPI, candidateId) {
  const tab = window.open('', '_blank');
  try {
    const blob = await recruitmentAPI.getResume(candidateId);
    const url = URL.createObjectURL(blob);
    if (tab) tab.location.href = url;
    else window.location.href = url;
    setTimeout(() => URL.revokeObjectURL(url), 10 * 60 * 1000);
  } catch (err) {
    if (tab) tab.close();
    throw err;
  }
}
