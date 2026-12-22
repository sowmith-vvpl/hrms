import { useCallback, useEffect, useRef, useState } from 'react';
import {
  X, Loader2, AlertCircle, Pencil, UserX, UserCheck, Building2, BadgeCheck, CalendarDays, Hourglass,
  Phone, Smartphone, Wallet, User, Languages, Lock, Briefcase, RefreshCw, Network,
} from 'lucide-react';
import { toast } from '../../components/ui';
import { inr } from '../../data/types';
import { employeeAPI } from '../../services/api';
import { initials } from '../../utils/candidateView';
import {
  daysLeftLabel, describeEmployeeError, formatDay, genderLabel, languageCountLabel,
} from '../../utils/employeeView';
import { readKiosk } from '../../utils/exitKiosk';
import { EmployeeExit } from './EmployeeExit';
import { EmployeeLetters } from './EmployeeLetters';
import { ExitPdfDialog } from './ExitPdf';
import { LetterDialog } from './LetterDialog';
import { ResignationDialog } from './ResignationDialog';

function Row({ icon: Icon, label, children, wide = false }) {
  return (
    <div className={`min-w-0 rounded-xl border border-line bg-canvas/60 p-3.5 ${wide ? 'sm:col-span-2' : ''}`}>
      <p className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
        <Icon className="h-3 w-3 shrink-0" /> {label}
      </p>
      <div className="mt-1 break-words text-sm font-semibold text-navy-900">{children}</div>
    </div>
  );
}

const Empty = () => <span className="font-medium text-slate-400">Not provided</span>;

/**
 * Slide-over with one employee. Company details come first, personal details below.
 * The server decides whether CTC is included; this screen never has to hide it.
 */
export function EmployeeDetail({ employeeId, onClose, onEdit, onChanged }) {
  const [employee, setEmployee] = useState(null);
  const [state, setState] = useState('loading'); // loading | ready | error
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [led, setLed] = useState([]); // teams this person leads: [{department_id, department_name, candidates, suggested}]
  const [successors, setSuccessors] = useState({});
  const [letter, setLetter] = useState(null); // null | { existing: letter | null }
  const [lettersVersion, setLettersVersion] = useState(0);
  const [resignation, setResignation] = useState(null); // null | { existing: exit | null }
  const [exitPdf, setExitPdf] = useState(null); // null | interview meta
  const closeRef = useRef(null);

  const load = useCallback(() => {
    let cancelled = false;
    setState('loading');
    setError('');
    employeeAPI
      .get(employeeId)
      .then((data) => {
        if (cancelled) return;
        setEmployee(data);
        setState('ready');
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err.message || 'Could not open this employee');
        setState('error');
      });
    return () => { cancelled = true; };
  }, [employeeId]);

  useEffect(() => {
    setEmployee(null);
    setConfirming(false);
    return load();
  }, [load]);

  // The page behind stops scrolling and focus lands on the close button (once, on open)
  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    closeRef.current?.focus();
    return () => { document.body.style.overflow = previous; };
  }, []);

  // Escape closes (not while a change is being saved, and not while a letter is open on top)
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape' && !busy && !letter && !resignation && !exitPdf && !readKiosk()) onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [busy, letter, resignation, exitPdf, onClose]);

  const closeLetter = useCallback(() => setLetter(null), []);
  const closeResignation = useCallback(() => setResignation(null), []);
  const closeExitPdf = useCallback(() => setExitPdf(null), []);

  // A change made elsewhere (the exit interview screen, a resignation): show it without a loading flash
  const refresh = useCallback(() => {
    employeeAPI.get(employeeId).then((fresh) => {
      setEmployee(fresh);
      setLettersVersion((v) => v + 1); // the relieving letter may have been prepared meanwhile
    }).catch(() => {});
    onChanged();
  }, [employeeId, onChanged]);

  const resignationSaved = (saved) => {
    setEmployee(saved);
    setLettersVersion((v) => v + 1);
    setResignation(null);
    onChanged();
  };

  const startConfirm = async () => {
    setConfirming(true);
    setLed([]);
    setSuccessors({});
    if (!employee?.is_active) return;
    try {
      const data = await employeeAPI.getLeadership(employee.id);
      const teams = data.departments || [];
      setLed(teams);
      setSuccessors(Object.fromEntries(teams.filter((t) => t.suggested).map((t) => [t.department_id, t.suggested])));
    } catch {
      /* the server still asks for a successor if one is needed */
    }
  };

  const toggleActive = async () => {
    if (!employee || busy) return;
    setBusy(true);
    try {
      const next = employee.is_active
        ? await employeeAPI.deactivate(employee.id, successors)
        : await employeeAPI.reactivate(employee.id);
      setEmployee(next);
      setConfirming(false);
      toast(next.is_active ? `${next.full_name} is active again` : `${next.full_name} marked as absconded`);
      onChanged();
    } catch (err) {
      toast(describeEmployeeError(err), 'error');
    } finally {
      setBusy(false);
    }
  };

  const access = employee?.access || {};
  const serving = employee?.is_active && employee?.exit?.state === 'serving';
  const absconded = !employee?.is_active && (employee?.exit?.state === 'absconded' || employee?.exit?.status === 'absconded');

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label="Employee details">
      <button type="button" aria-label="Close" className="absolute inset-0 bg-navy-900/50 backdrop-blur-[1px]" onClick={() => !busy && onClose()} />
      <aside className="relative flex h-full w-full max-w-xl animate-fade-up flex-col overflow-hidden bg-white shadow-2xl">
        <div className="relative shrink-0 bg-navy-900 px-5 py-5 sm:px-7">
          <div className="absolute -right-8 -top-8 h-32 w-32 rounded-full bg-gold-500/10 blur-2xl" />
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            disabled={busy}
            aria-label="Close"
            className="absolute right-3 top-3 rounded-lg p-2 text-slate-300 transition hover:bg-white/10 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
          {employee ? (
            <div className="relative flex items-center gap-4 pr-8">
              <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-gold-400 to-gold-600 text-base font-bold text-navy-900">
                {initials(employee.full_name)}
              </span>
              <div className="min-w-0">
                <h2 className="break-words font-display text-lg font-semibold text-white sm:text-xl">{employee.full_name}</h2>
                <p className="truncate text-xs text-slate-300">{employee.designation || 'No designation'}</p>
                <span
                  className={`badge mt-2 ${
                    !employee.is_active
                      ? 'bg-rose-500/15 text-rose-300 ring-1 ring-rose-400/30'
                      : serving
                        ? 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-400/30'
                        : 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-400/30'
                  }`}
                >
                  {!employee.is_active
                    ? (absconded ? 'Absconded' : 'Left')
                    : serving ? `Serving notice · ${daysLeftLabel(employee.exit.days_left)}` : 'Working here'}
                </span>
              </div>
            </div>
          ) : (
            <p className="relative text-sm font-semibold text-white">Employee</p>
          )}
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-7">
          {state === 'loading' && (
            <p className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading…
            </p>
          )}

          {state === 'error' && (
            <div className="space-y-3 py-12 text-center">
              <AlertCircle className="mx-auto h-8 w-8 text-rose-500" />
              <p className="text-sm font-semibold text-navy-900">{error}</p>
              <button type="button" onClick={load} className="btn-ghost inline-flex items-center gap-1.5">
                <RefreshCw className="h-3.5 w-3.5" /> Try again
              </button>
            </div>
          )}

          {state === 'ready' && employee && (
            <div className="space-y-7">
              {/* ===== Company details ===== */}
              <section>
                <h3 className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">
                  <Building2 className="h-3.5 w-3.5" /> Company details
                </h3>
                <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Row icon={BadgeCheck} label="Employee ID"><span className="num">{employee.employee_id}</span></Row>
                  <Row icon={Building2} label="Department">{employee.department || <Empty />}</Row>
                  <Row icon={Briefcase} label="Designation">{employee.designation || <Empty />}</Row>
                  <Row icon={CalendarDays} label="Date of joining"><span className="num">{formatDay(employee.date_of_joining)}</span></Row>
                  <Row icon={Hourglass} label="Experience in VVL">
                    {employee.tenure?.label || <Empty />}
                  </Row>
                  <Row icon={User} label="Reports to">
                    {employee.reports_to?.full_name || <Empty />}
                    {employee.tree?.reports_to_locked && (
                      <span className="ml-2 text-[10px] text-slate-400">set by the organization tree</span>
                    )}
                  </Row>
                  <Row icon={Network} label="Organization tree">
                    {employee.tree?.on_tree
                      ? `On the tree · ${String(employee.tree.level || '').replace('_', ' ').toLowerCase()}${employee.tree.team_name ? ` of ${employee.tree.team_name}` : ''}${employee.tree.manager ? ` · under ${employee.tree.manager}` : ''}`
                      : <span className="text-slate-400">Not on the organization tree yet (add them from the Dashboard → Organization Tree)</span>}
                  </Row>
                  <Row icon={Hourglass} label="Lifecycle" wide>
                    {employee.lifecycle?.probation
                      ? `${employee.lifecycle.probation.staff_type} · probation ends ${formatDay(employee.lifecycle.probation.probation_end_date)}`
                      : 'In the directory · probation not started'}
                    {` · ${employee.lifecycle?.assets_assigned || 0} asset${employee.lifecycle?.assets_assigned === 1 ? '' : 's'} assigned`}
                    {employee.lifecycle?.appraisal
                      ? ` · appraisal ${employee.lifecycle.appraisal.status}`
                      : ' · no appraisal yet'}
                  </Row>
                  <Row icon={Smartphone} label="Company phone assigned">
                    {employee.company_phone ? <span className="num">{employee.company_phone}</span> : <Empty />}
                  </Row>
                  <Row icon={Wallet} label="Current CTC" wide>
                    {employee.ctc_visible ? (
                      employee.current_ctc === null || employee.current_ctc === undefined ? (
                        <Empty />
                      ) : (
                        <span className="num">
                          {inr(employee.current_ctc)} <span className="text-xs font-medium text-slate-500">per year</span>
                        </span>
                      )
                    ) : (
                      <span className="inline-flex items-center gap-1.5 font-medium text-slate-400">
                        <Lock className="h-3.5 w-3.5" /> Restricted for your role
                      </span>
                    )}
                  </Row>
                </div>
              </section>

              {/* ===== Personal details ===== */}
              <section>
                <h3 className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">
                  <User className="h-3.5 w-3.5" /> Personal details
                </h3>
                <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Row icon={Phone} label="Contact number"><span className="num">{employee.contact_number}</span></Row>
                  <Row icon={Phone} label="Alternative contact number">
                    {employee.alt_contact_number ? <span className="num">{employee.alt_contact_number}</span> : <Empty />}
                  </Row>
                  <Row icon={User} label="Gender">{employee.gender ? genderLabel(employee.gender) : <Empty />}</Row>
                  <Row icon={Languages} label="Languages known">
                    {employee.languages_count > 0 ? languageCountLabel(employee.languages_count) : <Empty />}
                  </Row>
                  {employee.languages_count > 0 && (
                    <div className="flex flex-wrap gap-1.5 sm:col-span-2">
                      {employee.languages.map((l) => (
                        <span key={l} className="rounded-full bg-navy-900 px-3 py-1 text-xs font-semibold text-gold-400">{l}</span>
                      ))}
                    </div>
                  )}
                </div>
              </section>

              <EmployeeExit
                employee={employee}
                onRecord={() => setResignation({ existing: null })}
                onChange={() => setResignation({ existing: employee.exit })}
                onOpenPdf={setExitPdf}
                onOpenLetter={(existing) => setLetter({ existing })}
                onGenerateLetter={() => setLetter({ existing: null })}
                onSaved={resignationSaved}
                onRefresh={refresh}
                onReinstate={() => setConfirming(true)}
              />

              {access.generate_letters && (
                <EmployeeLetters
                  employee={employee}
                  refreshKey={lettersVersion}
                  onGenerate={() => setLetter({ existing: null })}
                  onOpen={(existing) => setLetter({ existing })}
                />
              )}

              <p className="text-[11px] text-slate-400">
                Added by {employee.created_by_name || '—'}{employee.created_at ? ` · ${formatDay(employee.created_at.slice(0, 10))}` : ''}
              </p>
            </div>
          )}
        </div>

        {state === 'ready' && employee && (access.edit || access.deactivate) && (
          <div className="shrink-0 border-t border-line bg-canvas/60 px-5 py-3.5 sm:px-7">
            {confirming ? (
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-xs font-semibold text-navy-900">
                  {employee.is_active
                    ? `Mark ${employee.full_name} as absconded${employee.exit ? ' (ending the notice period without serving it)' : ''}? They will count as LEFT in reports. You can bring them back any time.`
                    : `Mark ${employee.full_name} as working here again? The earlier exit stays on record.`}
                </p>
                {employee.is_active && led.some((t) => t.candidates.length > 0) && (
                  <div className="w-full space-y-2 sm:order-last sm:basis-full">
                    {led.filter((t) => t.candidates.length > 0).map((t) => (
                      <label key={t.department_id} className="block">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                          {employee.full_name} leads the {t.department_name} team. Next team lead
                        </span>
                        <select
                          className="input-base mt-1"
                          value={successors[t.department_id] || ''}
                          onChange={(e) => setSuccessors((s) => ({ ...s, [t.department_id]: Number(e.target.value) }))}
                        >
                          {t.candidates.map((c) => (
                            <option key={c.profile_id} value={c.profile_id}>{c.name}{c.designation ? ` · ${c.designation}` : ''}</option>
                          ))}
                        </select>
                      </label>
                    ))}
                    <p className="text-[10px] text-slate-400">The team and its people stay as they are; only the lead changes.</p>
                  </div>
                )}
                <div className="flex gap-2">
                  <button type="button" className="btn-ghost" onClick={() => setConfirming(false)} disabled={busy}>Cancel</button>
                  <button type="button" className="btn-gold inline-flex items-center gap-1.5" onClick={toggleActive} disabled={busy}>
                    {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Yes, confirm
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex flex-wrap items-center justify-end gap-2">
                {access.deactivate && (
                  <button type="button" className="btn-ghost inline-flex items-center gap-1.5" onClick={startConfirm}>
                    {employee.is_active ? <UserX className="h-3.5 w-3.5" /> : <UserCheck className="h-3.5 w-3.5" />}
                    {employee.is_active ? 'Absconded' : 'Working here again'}
                  </button>
                )}
                {access.edit && (
                  <button type="button" className="btn-gold inline-flex items-center gap-1.5" onClick={() => onEdit(employee)}>
                    <Pencil className="h-3.5 w-3.5" /> Edit details
                  </button>
                )}
              </div>
            )}
          </div>
        )}
      </aside>

      {resignation && employee && (
        <ResignationDialog
          employee={employee}
          existing={resignation.existing}
          onClose={closeResignation}
          onSaved={resignationSaved}
        />
      )}

      {exitPdf && employee && (
        <ExitPdfDialog interview={exitPdf} employeeName={employee.full_name} onClose={closeExitPdf} />
      )}

      {letter && employee && (
        <LetterDialog
          employee={employee}
          existing={letter.existing}
          onClose={closeLetter}
          onIssued={() => setLettersVersion((v) => v + 1)}
        />
      )}
    </div>
  );
}
