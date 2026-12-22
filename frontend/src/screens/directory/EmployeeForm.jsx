import { useEffect, useMemo, useRef, useState } from 'react';
import { X, Loader2, Save, Plus } from 'lucide-react';
import { toast } from '../../components/ui';
import { LANGUAGES } from '../../data/types';
import { employeeAPI } from '../../services/api';
import { GENDER_OPTIONS, describeEmployeeError, todayIso } from '../../utils/employeeView';

const MAX_LANGUAGE_LENGTH = 50;

const asText = (v) => (v === null || v === undefined ? '' : String(v));
const textOrNull = (v) => {
  const t = String(v ?? '').trim();
  return t || null;
};
const digitsOnly = (v) => String(v ?? '').replace(/[^\d]/g, '');

function blankForm() {
  return {
    employee_id: '', full_name: '', department: '', designation: '', date_of_joining: '',
    company_phone: '', current_ctc: '', contact_number: '', alt_contact_number: '', gender: '', languages: [],
  };
}

function fromEmployee(e) {
  return {
    employee_id: asText(e.employee_id),
    full_name: asText(e.full_name),
    department: asText(e.department),
    designation: asText(e.designation),
    date_of_joining: asText(e.date_of_joining),
    company_phone: asText(e.company_phone),
    current_ctc: asText(e.current_ctc),
    contact_number: asText(e.contact_number),
    alt_contact_number: asText(e.alt_contact_number),
    gender: asText(e.gender),
    languages: Array.isArray(e.languages) ? [...e.languages] : [],
  };
}

function Field({ label, required = false, hint, children }) {
  return (
    <label className="block min-w-0">
      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
        {label}{required && <span className="text-rose-500"> *</span>}
      </span>
      <div className="mt-1">{children}</div>
      {hint && <span className="mt-1 block text-[11px] text-slate-500">{hint}</span>}
    </label>
  );
}

/**
 * "Reports to": pick another person from the directory (optional).
 * `value` is { id, full_name } or null. Searches the working employees as the user types.
 */
function ReportsToPicker({ value, onChange, selfId }) {
  const [text, setText] = useState('');
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const requestId = useRef(0);

  useEffect(() => {
    const query = text.trim();
    if (query.length < 2) {
      requestId.current += 1;
      setResults([]);
      setSearching(false);
      return undefined;
    }
    const mine = ++requestId.current;
    setSearching(true);
    const t = setTimeout(() => {
      employeeAPI
        .list({ search: query, status: 'active', limit: 6 })
        .then((data) => {
          if (mine !== requestId.current) return;
          setResults((data.items || []).filter((p) => p.id !== selfId));
          setSearching(false);
        })
        .catch(() => { if (mine === requestId.current) setSearching(false); });
    }, 300);
    return () => clearTimeout(t);
  }, [text, selfId]);

  if (value) {
    return (
      <div className="flex items-center justify-between gap-2 rounded-xl border border-line bg-canvas px-3.5 py-2.5">
        <span className="truncate text-sm font-semibold text-navy-900">{value.full_name}</span>
        <button type="button" className="shrink-0 text-xs font-semibold text-slate-500 hover:text-navy-900" onClick={() => onChange(null)}>
          Remove
        </button>
      </div>
    );
  }
  return (
    <div className="relative">
      <input
        className="input-base"
        value={text}
        maxLength={100}
        autoComplete="off"
        onChange={(e) => setText(e.target.value)}
        placeholder="Search by name or employee ID"
        aria-label="Search for the person this employee reports to"
      />
      {text.trim().length >= 2 && (
        <ul className="absolute z-10 mt-1 max-h-56 w-full overflow-y-auto rounded-xl border border-line bg-white py-1 shadow-lift">
          {searching && <li className="px-3.5 py-2 text-xs text-slate-500">Searching…</li>}
          {!searching && results.length === 0 && <li className="px-3.5 py-2 text-xs text-slate-500">No one found</li>}
          {results.map((p) => (
            <li key={p.id}>
              <button
                type="button"
                className="block w-full px-3.5 py-2 text-left hover:bg-canvas"
                onClick={() => { onChange({ id: p.id, full_name: p.full_name }); setText(''); setResults([]); }}
              >
                <span className="block truncate text-sm font-semibold text-navy-900">{p.full_name}</span>
                <span className="num block truncate text-[11px] text-slate-500">{p.employee_id}{p.designation ? ` · ${p.designation}` : ''}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const SectionHead = ({ children }) => (
  <h3 className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">{children}</h3>
);

/**
 * Add / edit an employee. Same order as the detail view: company details first, personal below.
 * CTC is only offered (and only sent) when the server says this role may set it.
 */
export function EmployeeForm({ employee, prefill, departments, canSetCtc, onClose, onSaved }) {
  const isEdit = Boolean(employee);
  const [form, setForm] = useState(() => {
    if (employee) return fromEmployee(employee);
    return {
      ...blankForm(),
      full_name: prefill?.full_name || '',
      department: prefill?.department || '',
      designation: prefill?.designation || '',
      date_of_joining: prefill?.date_of_joining || '',
      contact_number: prefill?.contact_number || '',
      languages: Array.isArray(prefill?.languages) ? prefill.languages : [],
    };
  });
  const [otherLanguage, setOtherLanguage] = useState('');
  const [reportsTo, setReportsTo] = useState(employee?.reports_to || null);
  const [saving, setSaving] = useState(false);
  const inFlight = useRef(false);
  const firstField = useRef(null);

  const patch = (changes) => setForm((f) => ({ ...f, ...changes }));

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    firstField.current?.focus();
    return () => { document.body.style.overflow = previous; };
  }, []);

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape' && !saving) onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [saving, onClose]);

  // Active departments, plus the one this person already has (it may have been deactivated since)
  const departmentNames = useMemo(() => {
    const names = departments.filter((d) => d.is_active !== false).map((d) => d.department_name);
    if (form.department && !names.includes(form.department)) names.unshift(form.department);
    return names;
  }, [departments, form.department]);

  const languageChoices = useMemo(() => {
    const extra = form.languages.filter((l) => !LANGUAGES.includes(l));
    return [...LANGUAGES, ...extra];
  }, [form.languages]);

  const toggleLanguage = (l) =>
    patch({ languages: form.languages.includes(l) ? form.languages.filter((x) => x !== l) : [...form.languages, l] });

  const addOtherLanguage = () => {
    const name = otherLanguage.trim();
    if (!name) return;
    const existing = languageChoices.find((l) => l.toLowerCase() === name.toLowerCase());
    const chosen = existing || name;
    if (!form.languages.includes(chosen)) patch({ languages: [...form.languages, chosen] });
    setOtherLanguage('');
  };

  const submit = async (e) => {
    e.preventDefault();
    if (inFlight.current) return;

    const id = form.employee_id.trim();
    const name = form.full_name.trim();
    if (!id) return toast('Enter the Employee ID', 'error');
    if (!name) return toast('Enter the employee name', 'error');
    if (!form.department) return toast('Choose a department', 'error');
    if (!form.date_of_joining) return toast('Choose the date of joining', 'error');
    if (!form.contact_number.trim()) return toast('Enter the contact number', 'error');

    const payload = {
      employee_id: id,
      full_name: name,
      department: form.department,
      designation: textOrNull(form.designation),
      date_of_joining: form.date_of_joining,
      company_phone: textOrNull(form.company_phone),
      contact_number: form.contact_number.trim(),
      alt_contact_number: textOrNull(form.alt_contact_number),
      gender: form.gender || null,
      languages: form.languages,
      reports_to_id: reportsTo ? reportsTo.id : null,
    };
    if (canSetCtc) payload.current_ctc = form.current_ctc === '' ? null : parseInt(form.current_ctc, 10);

    inFlight.current = true;
    setSaving(true);
    try {
      const saved = isEdit ? await employeeAPI.update(employee.id, payload) : await employeeAPI.create(payload);
      toast(isEdit ? `${saved.full_name} updated` : `${saved.full_name} added to the directory`);
      onSaved(saved);
    } catch (err) {
      toast(describeEmployeeError(err), 'error');
    } finally {
      inFlight.current = false;
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-4" role="dialog" aria-modal="true" aria-label={isEdit ? 'Edit employee' : 'Add employee'}>
      <button type="button" aria-label="Close" className="absolute inset-0 bg-navy-900/50 backdrop-blur-[1px]" onClick={() => !saving && onClose()} />
      <form
        onSubmit={submit}
        noValidate
        className="relative flex max-h-[95vh] w-full max-w-2xl animate-fade-up flex-col overflow-hidden rounded-t-2xl bg-white shadow-2xl sm:rounded-2xl"
      >
        <div className="flex shrink-0 items-center justify-between gap-3 bg-navy-900 px-5 py-4 sm:px-7">
          <div className="min-w-0">
            <h2 className="font-display text-base font-semibold text-white sm:text-lg">{isEdit ? 'Edit employee' : 'Add employee'}</h2>
            <p className="truncate text-[11px] text-slate-300">Fields marked * are required</p>
          </div>
          <button type="button" onClick={onClose} disabled={saving} aria-label="Close" className="rounded-lg p-2 text-slate-300 transition hover:bg-white/10 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="min-h-0 flex-1 space-y-7 overflow-y-auto px-5 py-5 sm:px-7">
          <section className="space-y-3">
            <SectionHead>Company details</SectionHead>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label="Employee ID" required>
                <input ref={firstField} className="input-base num" value={form.employee_id} maxLength={50} autoComplete="off"
                  onChange={(e) => patch({ employee_id: e.target.value })} placeholder="e.g. VVL-0142" />
              </Field>
              <Field label="Full name" required>
                <input className="input-base" value={form.full_name} maxLength={150} autoComplete="off"
                  onChange={(e) => patch({ full_name: e.target.value })} placeholder="Full name" />
              </Field>
              <Field
                label="Department"
                required
                hint={departmentNames.length === 0 ? 'No departments yet. Add them from Team Management → Manage Departments.' : undefined}
              >
                <select className="input-base" value={form.department} onChange={(e) => patch({ department: e.target.value })}>
                  <option value="">Select department…</option>
                  {departmentNames.map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
              </Field>
              <Field label="Designation">
                <input className="input-base" value={form.designation} maxLength={150} autoComplete="off"
                  onChange={(e) => patch({ designation: e.target.value })} placeholder="e.g. Collections Executive" />
              </Field>
              <Field label="Date of joining" required>
                <input type="date" className="input-base num" value={form.date_of_joining} min="1950-01-01"
                  max={`${Number(todayIso().slice(0, 4)) + 1}-12-31`}
                  onChange={(e) => patch({ date_of_joining: e.target.value })} />
              </Field>
              <Field label="Company phone assigned">
                <input className="input-base num" inputMode="tel" value={form.company_phone} maxLength={30} autoComplete="off"
                  onChange={(e) => patch({ company_phone: e.target.value.replace(/[^\d+\s-]/g, '') })} placeholder="Number given by the company" />
              </Field>
              {employee?.tree?.reports_to_locked ? (
                <Field label="Reports to" hint="Set by the organization tree. Change it there (edit the person, then Reports to).">
                  <p className="input-base bg-slate-50 text-slate-600">{reportsTo?.full_name || employee.tree.manager || '—'}</p>
                </Field>
              ) : (
                <Field label="Reports to" hint="Optional. Printed on the exit interview.">
                  <ReportsToPicker value={reportsTo} onChange={setReportsTo} selfId={employee?.id} />
                </Field>
              )}
              {canSetCtc && (
                <Field label="Current CTC (₹ per year)" hint="Only people with salary access can see or change this.">
                  <input className="input-base num" inputMode="numeric" value={form.current_ctc ? Number(form.current_ctc).toLocaleString('en-IN') : ''}
                    autoComplete="off" maxLength={14}
                    onChange={(e) => patch({ current_ctc: digitsOnly(e.target.value).replace(/^0+(?=\d)/, '') })} placeholder="e.g. 4,80,000" />
                </Field>
              )}
            </div>
          </section>

          <section className="space-y-3">
            <SectionHead>Personal details</SectionHead>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label="Contact number" required>
                <input className="input-base num" inputMode="tel" value={form.contact_number} maxLength={30} autoComplete="off"
                  onChange={(e) => patch({ contact_number: e.target.value.replace(/[^\d+\s-]/g, '') })} placeholder="Mobile number" />
              </Field>
              <Field label="Alternative contact number">
                <input className="input-base num" inputMode="tel" value={form.alt_contact_number} maxLength={30} autoComplete="off"
                  onChange={(e) => patch({ alt_contact_number: e.target.value.replace(/[^\d+\s-]/g, '') })} placeholder="Another number to reach them" />
              </Field>
              <Field label="Gender">
                <select className="input-base" value={form.gender} onChange={(e) => patch({ gender: e.target.value })}>
                  <option value="">Not specified</option>
                  {GENDER_OPTIONS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
                </select>
              </Field>
            </div>

            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Languages known</span>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {languageChoices.map((l) => {
                  const on = form.languages.includes(l);
                  return (
                    <button
                      key={l}
                      type="button"
                      aria-pressed={on}
                      onClick={() => toggleLanguage(l)}
                      className={`rounded-full px-3 py-1.5 text-xs font-semibold transition-all duration-200 ${
                        on ? 'bg-navy-900 text-gold-400 shadow-card' : 'border border-line bg-canvas text-slate-500 hover:border-gold-500/50 hover:text-navy-900'
                      }`}
                    >
                      {l}
                    </button>
                  );
                })}
              </div>
              <div className="mt-2 flex max-w-sm gap-2">
                <input
                  className="input-base"
                  value={otherLanguage}
                  maxLength={MAX_LANGUAGE_LENGTH}
                  onChange={(e) => setOtherLanguage(e.target.value.replace(/[^\p{L}\s.-]/gu, ''))}
                  onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addOtherLanguage(); } }}
                  placeholder="Another language"
                  aria-label="Another language"
                  autoComplete="off"
                />
                <button type="button" className="btn-ghost inline-flex shrink-0 items-center gap-1" onClick={addOtherLanguage}>
                  <Plus className="h-3.5 w-3.5" /> Add
                </button>
              </div>
            </div>
          </section>
        </div>

        <div className="flex shrink-0 flex-col-reverse gap-2 border-t border-line bg-canvas/60 px-5 py-3.5 sm:flex-row sm:justify-end sm:px-7">
          <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="submit" className="btn-gold inline-flex items-center justify-center gap-1.5" disabled={saving}>
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
            {isEdit ? 'Save changes' : 'Add employee'}
          </button>
        </div>
      </form>
    </div>
  );
}
