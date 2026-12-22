/** Display helpers for the Employee Directory. */

export const GENDER_OPTIONS = [
  { value: 'female', label: 'Female' },
  { value: 'male', label: 'Male' },
  { value: 'other', label: 'Other' },
];

export const genderLabel = (value) => GENDER_OPTIONS.find((g) => g.value === value)?.label || '—';

/** "2022-03-15" -> "15 Mar 2022". Date-only values are read as calendar days, never shifted by time zone. */
export function formatDay(value) {
  if (!value) return '—';
  const [y, m, d] = String(value).slice(0, 10).split('-').map(Number);
  if (!y || !m || !d) return '—';
  return new Date(y, m - 1, d).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}

/** Today as YYYY-MM-DD in the browser's calendar (used only to bound the date picker). */
export function todayIso() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/** The calendar day `days` from today (negative = in the past) as YYYY-MM-DD */
export function shiftTodayIso(days) {
  const d = new Date();
  d.setDate(d.getDate() + days);
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export const languageCountLabel = (count) => `${count} ${count === 1 ? 'language' : 'languages'}`;

/** Server validation errors as one readable line: "Contact number: …". */
const FIELD_LABELS = {
  employee_id: 'Employee ID',
  full_name: 'Name',
  department: 'Department',
  designation: 'Designation',
  date_of_joining: 'Date of joining',
  company_phone: 'Company phone',
  current_ctc: 'Current CTC',
  contact_number: 'Contact number',
  alt_contact_number: 'Alternative contact number',
  gender: 'Gender',
  languages: 'Languages',
  reports_to_id: 'Reports to',
  resignation_date: 'Resignation date',
  last_working_day: 'Last working day',
};

/** Whole days from one YYYY-MM-DD to another (b - a), counted on the calendar so time zones never shift it */
export function daysBetween(a, b) {
  const parse = (v) => {
    const [y, m, d] = String(v).slice(0, 10).split('-').map(Number);
    return Date.UTC(y, m - 1, d);
  };
  return Math.round((parse(b) - parse(a)) / 86400000);
}

/** The calendar day `days` after a YYYY-MM-DD, as YYYY-MM-DD */
export function addDaysIso(value, days) {
  const [y, m, d] = String(value).slice(0, 10).split('-').map(Number);
  const out = new Date(Date.UTC(y, m - 1, d + days));
  const pad = (n) => String(n).padStart(2, '0');
  return `${out.getUTCFullYear()}-${pad(out.getUTCMonth() + 1)}-${pad(out.getUTCDate())}`;
}

export const daysLeftLabel = (days) =>
  days <= 0 ? 'Last working day is today' : `${days} ${days === 1 ? 'day' : 'days'} left`;

export function describeEmployeeError(err) {
  const detail = err?.data?.detail;
  if (err?.status === 422 && Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((d) => {
        const key = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : '';
        const label = FIELD_LABELS[key] || 'Field';
        return `${label}: ${String(d.msg || 'is not valid').replace(/^Value error, /, '')}`;
      })
      .join(' · ');
  }
  return err?.message || 'Something went wrong. Please try again.';
}
