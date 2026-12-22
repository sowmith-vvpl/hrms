import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Search, UserPlus, FileText, Award, Loader2, AlertCircle, RefreshCw, Building2, CalendarDays, BadgeCheck, Hourglass, Users,
} from 'lucide-react';
import { toast } from '../../components/ui';
import { useDepartments } from '../../hooks/useDepartments';
import { employeeAPI } from '../../services/api';
import { initials } from '../../utils/candidateView';
import { daysLeftLabel, formatDay } from '../../utils/employeeView';
import { CertificateDialog } from './CertificateDialog';
import { EmployeeDetail } from './EmployeeDetail';
import { EmployeeForm } from './EmployeeForm';
import { LetterDialog } from './LetterDialog';

const PAGE_SIZE = 60;
const SEARCH_DELAY_MS = 300;
const STATUS_TABS = [
  ['active', 'Working here'],
  ['serving', 'Serving notice'], // only offered to roles that may see resignations
  ['inactive', 'Left'],
];

/** The real employee directory: search, filter, open a person, add and edit. */
export function EmployeeDirectory({ prefill = null, onPrefillUsed, openEmployeeId = null, onOpenedEmployee }) {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [counts, setCounts] = useState({ active: 0, inactive: 0 });
  const [access, setAccess] = useState({});
  const [state, setState] = useState('loading'); // loading | ready | error
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState('');

  const [searchText, setSearchText] = useState('');
  const [search, setSearch] = useState('');
  const [department, setDepartment] = useState('');
  const [status, setStatus] = useState('active');

  const [selectedId, setSelectedId] = useState(null);
  const [form, setForm] = useState(null); // null | { employee: object | null }
  const [letterOpen, setLetterOpen] = useState(false); // a letter for someone not in the directory
  const [certificateOpen, setCertificateOpen] = useState(false);

  const { departments, fetchDepartments } = useDepartments();
  const requestId = useRef(0);

  useEffect(() => { fetchDepartments(true); }, [fetchDepartments]);

  // Wait for a pause in typing before asking the server
  useEffect(() => {
    const t = setTimeout(() => setSearch(searchText.trim()), SEARCH_DELAY_MS);
    return () => clearTimeout(t);
  }, [searchText]);

  const load = useCallback(async (append = false, offset = 0) => {
    const mine = ++requestId.current; // an older, slower answer must never replace a newer one
    if (append) setLoadingMore(true);
    else setState('loading');
    try {
      const data = await employeeAPI.list({ search, department, status, limit: PAGE_SIZE, offset });
      if (mine !== requestId.current) return;
      setItems((prev) => (append ? [...prev, ...data.items] : data.items));
      setTotal(data.total);
      setCounts(data.counts || { active: 0, inactive: 0 });
      setAccess(data.access || {});
      setError('');
      setState('ready');
    } catch (err) {
      if (mine !== requestId.current) return;
      if (append) toast(err.message || 'Could not load more', 'error');
      else {
        setError(err.message || 'Could not load the directory');
        setState('error');
      }
    } finally {
      if (mine === requestId.current) setLoadingMore(false);
    }
  }, [search, department, status]);

  useEffect(() => { load(false, 0); }, [load]);

  useEffect(() => {
    if (!prefill) return;
    setForm({ employee: null, prefill });
    onPrefillUsed?.();
  }, [prefill, onPrefillUsed]);

  useEffect(() => {
    if (openEmployeeId == null) return;
    setSelectedId(openEmployeeId);
    onOpenedEmployee?.();
  }, [openEmployeeId, onOpenedEmployee]);

  const closeDetail = useCallback(() => setSelectedId(null), []);
  const closeForm = useCallback(() => setForm(null), []);
  const closeLetter = useCallback(() => setLetterOpen(false), []);
  const closeCertificate = useCallback(() => setCertificateOpen(false), []);

  const afterSave = (saved) => {
    setForm(null);
    setSelectedId(saved.id);
    load(false, 0);
  };

  const departmentFilterOptions = departments.map((d) => d.department_name);

  return (
    <>
      <div className="flex animate-fade-up flex-col gap-3 lg:flex-row lg:items-center" style={{ animationDelay: '100ms' }}>
        <div className="relative flex-1 lg:max-w-sm">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            placeholder="Search name, employee ID or phone…"
            className="input-base pl-9"
            maxLength={100}
            aria-label="Search employees"
          />
        </div>
        <select
          className="input-base lg:w-56"
          value={department}
          onChange={(e) => setDepartment(e.target.value)}
          aria-label="Filter by department"
        >
          <option value="">All departments</option>
          {departmentFilterOptions.map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
        <div className="flex gap-1 overflow-x-auto rounded-xl border border-line bg-white p-1 shadow-card">
          {STATUS_TABS.filter(([value]) => value !== 'serving' || counts.serving !== undefined).map(([value, label]) => (
            <button
              key={value}
              type="button"
              onClick={() => setStatus(value)}
              className={`flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition-all ${
                status === value ? 'bg-navy-900 text-white shadow-card' : 'text-slate-500 hover:text-navy-900'
              }`}
            >
              {label}
              <span className="num rounded-full bg-white/15 px-1.5 text-[10px]">{counts[value] ?? 0}</span>
            </button>
          ))}
        </div>
        {(access.generate_letters || access.create) && (
          <div className="flex flex-col gap-2 sm:flex-row lg:ml-auto">
            {access.generate_letters && (
              <button type="button" className="btn-ghost inline-flex items-center justify-center gap-1.5" onClick={() => setCertificateOpen(true)}>
                <Award className="h-4 w-4" /> Certificate
              </button>
            )}
            {access.generate_letters && (
              <button type="button" className="btn-ghost inline-flex items-center justify-center gap-1.5" onClick={() => setLetterOpen(true)}>
                <FileText className="h-4 w-4" /> Generate letter
              </button>
            )}
            {access.create && (
              <button type="button" className="btn-gold inline-flex items-center justify-center gap-1.5" onClick={() => setForm({ employee: null })}>
                <UserPlus className="h-4 w-4" /> Add employee
              </button>
            )}
          </div>
        )}
      </div>

      {state === 'loading' && (
        <p className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading the directory…
        </p>
      )}

      {state === 'error' && (
        <div className="card space-y-3 p-8 text-center">
          <AlertCircle className="mx-auto h-8 w-8 text-rose-500" />
          <p className="text-sm font-semibold text-navy-900">{error}</p>
          <button type="button" className="btn-ghost inline-flex items-center gap-1.5" onClick={() => load(false, 0)}>
            <RefreshCw className="h-3.5 w-3.5" /> Try again
          </button>
        </div>
      )}

      {state === 'ready' && items.length === 0 && (
        <div className="card p-10 text-center">
          <Users className="mx-auto h-8 w-8 text-slate-300" />
          <p className="mt-3 text-sm font-semibold text-navy-900">
            {search || department
              ? 'No one matches this search'
              : status === 'active' ? 'No employees yet' : status === 'serving' ? 'No one is serving notice' : 'No one has left yet'}
          </p>
          {!search && !department && status === 'active' && access.create && (
            <p className="mt-1 text-xs text-slate-500">Use “Add employee” to start the directory.</p>
          )}
        </div>
      )}

      {state === 'ready' && items.length > 0 && (
        <>
          <div className="grid animate-fade-up grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {items.map((e) => (
              <button
                key={e.id}
                type="button"
                onClick={() => setSelectedId(e.id)}
                className="card card-hover p-5 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-gold-500"
              >
                <div className="flex items-start gap-3">
                  <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-navy-900 text-xs font-bold text-gold-400">
                    {initials(e.full_name)}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-bold text-navy-900">{e.full_name}</p>
                    <p className="truncate text-xs text-slate-500">{e.designation || 'No designation'}</p>
                    {e.is_active && e.exit?.state === 'serving' && (
                      <span className="badge mt-1.5 bg-amber-500/15 text-amber-800 ring-1 ring-amber-500/30">
                        Serving notice · {daysLeftLabel(e.exit.days_left)}
                      </span>
                    )}
                    {e.is_active && (
                      <span className={`badge mt-1.5 ml-1 ${e.on_tree ? 'bg-emerald-500/15 text-emerald-800 ring-1 ring-emerald-500/30' : 'bg-slate-100 text-slate-500 ring-1 ring-slate-200'}`}>
                        {e.on_tree ? 'On org tree' : 'Not on org tree'}
                      </span>
                    )}
                    {!e.is_active && (
                      <span className="badge mt-1.5 bg-rose-500/15 text-rose-800 ring-1 ring-rose-500/30">
                        {e.exit?.state === 'absconded' || e.exit?.status === 'absconded' ? 'Absconded' : 'Left'}
                      </span>
                    )}
                  </div>
                </div>
                <div className="mt-4 space-y-2 border-t border-line pt-3.5 text-[11px] text-slate-500">
                  <p className="num flex items-center gap-2"><BadgeCheck className="h-3.5 w-3.5 shrink-0 text-slate-300" /> {e.employee_id}</p>
                  <p className="flex items-center gap-2"><Building2 className="h-3.5 w-3.5 shrink-0 text-slate-300" /> <span className="truncate">{e.department || '—'}</span></p>
                  <p className="num flex items-center gap-2"><CalendarDays className="h-3.5 w-3.5 shrink-0 text-slate-300" /> Joined {formatDay(e.date_of_joining)}</p>
                  <p className="flex items-center gap-2"><Hourglass className="h-3.5 w-3.5 shrink-0 text-slate-300" /> {e.tenure?.label}</p>
                </div>
              </button>
            ))}
          </div>
          {items.length < total && (
            <div className="flex justify-center">
              <button type="button" className="btn-ghost inline-flex items-center gap-1.5" disabled={loadingMore} onClick={() => load(true, items.length)}>
                {loadingMore && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Show more ({total - items.length} left)
              </button>
            </div>
          )}
        </>
      )}

      {selectedId !== null && !form && (
        <EmployeeDetail
          key={selectedId}
          employeeId={selectedId}
          onClose={closeDetail}
          onEdit={(employee) => setForm({ employee })}
          onChanged={() => load(false, 0)}
        />
      )}

      {letterOpen && <LetterDialog onClose={closeLetter} />}
      {certificateOpen && <CertificateDialog onClose={closeCertificate} />}

      {form && (
        <EmployeeForm
          employee={form.employee}
          prefill={form.prefill}
          departments={departments}
          canSetCtc={Boolean(access.view_ctc)}
          onClose={closeForm}
          onSaved={afterSave}
        />
      )}
    </>
  );
}
