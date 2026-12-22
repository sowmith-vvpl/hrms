import { useEffect, useState } from 'react';
import {
  LogOut, Loader2, ClipboardList, Pencil, Undo2, Printer, Play, RotateCcw, Lock, CheckCircle2, Hourglass, FileText,
} from 'lucide-react';
import { toast } from '../../components/ui';
import { exitAPI } from '../../services/api';
import { daysBetween, daysLeftLabel, describeEmployeeError, formatDay, todayIso } from '../../utils/employeeView';
import { openKiosk } from '../../utils/exitKiosk';

const INTERVIEW_LABEL = {
  draft: 'With the employee, in progress',
  employee_done: 'Handed back, waiting for HR',
  final: 'Final',
};

/**
 * Resignation, notice period and exit interview of one employee.
 * Everything here is decided by the server; this only shows what the role is allowed to do:
 *   manage_exit     record / change / withdraw a resignation, reopen a finished interview
 *   exit_interview  start, continue and print the exit interview
 *   generate_letters  open the relieving letter, which is prepared automatically on the last working day
 */
export function EmployeeExit({ employee, onRecord, onChange, onOpenPdf, onOpenLetter, onGenerateLetter, onSaved, onRefresh, onReinstate }) {
  const access = employee.access || {};
  const exit = employee.exit || null;
  const [busy, setBusy] = useState('');
  const [confirmWithdraw, setConfirmWithdraw] = useState(false);
  const [earlier, setEarlier] = useState([]); // exit interviews of resignations that are over or were revoked

  const currentInterviewId = exit?.interview?.id ?? null;
  const interviewStatus = exit?.interview?.status ?? null;
  useEffect(() => {
    if (!access.exit_interview) { setEarlier([]); return undefined; }
    let cancelled = false;
    exitAPI
      .forEmployee(employee.id)
      .then((data) => { if (!cancelled) setEarlier((data.items || []).filter((i) => i.id !== currentInterviewId)); })
      .catch(() => { if (!cancelled) setEarlier([]); });
    return () => { cancelled = true; };
  }, [employee.id, employee.is_active, access.exit_interview, currentInterviewId, interviewStatus, exit?.status]);

  const canRecord = access.manage_exit && employee.is_active && !exit;
  if (!exit && !canRecord && earlier.length === 0) return null;

  const run = async (name, work, after) => {
    if (busy) return;
    setBusy(name);
    try {
      const result = await work();
      after?.(result);
    } catch (err) {
      toast(describeEmployeeError(err), 'error');
    } finally {
      setBusy('');
    }
  };

  const withdraw = () =>
    run('withdraw', () => exitAPI.withdraw(employee.id), (saved) => {
      setConfirmWithdraw(false);
      toast(`Resignation revoked. ${saved.full_name} is staying`);
      onSaved(saved);
    });

  const start = () =>
    run('start', () => exitAPI.start(employee.id), (interview) => openKiosk(interview.id, onRefresh));

  const reopen = (interview) =>
    run('reopen', () => exitAPI.reopen(interview.id), () => {
      toast('Exit interview reopened. HR needs to type their password again to change it');
      onRefresh();
    });

  const interview = exit?.interview || null;
  const waiting = exit && exit.state === 'serving';
  const total = exit ? Math.max(daysBetween(exit.resignation_date, exit.last_working_day), 1) : 1;
  const elapsed = exit ? Math.min(Math.max(daysBetween(exit.resignation_date, todayIso()), 0), total) : 0;
  const percent = Math.round((elapsed / total) * 100);

  return (
    <section>
      <h3 className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">
        <LogOut className="h-3.5 w-3.5" /> Resignation &amp; notice
      </h3>

      {!exit && (
        <div className="mt-3 flex flex-col gap-3 rounded-xl border border-dashed border-line px-3.5 py-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs text-slate-500">No resignation on record.</p>
          {canRecord && (
            <button type="button" className="btn-ghost inline-flex items-center justify-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={onRecord}>
              <LogOut className="h-3.5 w-3.5" /> Record resignation
            </button>
          )}
        </div>
      )}

      {exit && (
        <div className="mt-3 space-y-3">
          <div className={`rounded-xl border p-3.5 ${waiting ? 'border-amber-300/60 bg-amber-50' : 'border-line bg-canvas/60'}`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="flex items-center gap-1.5 text-sm font-bold text-navy-900">
                <Hourglass className="h-4 w-4 text-amber-600" />
                {waiting
                  ? 'Serving notice'
                  : exit.state === 'last_day'
                    ? 'Last working day today'
                    : exit.state === 'absconded' || exit.status === 'absconded'
                      ? 'Absconded'
                      : 'Left the company'}
              </p>
              {waiting && <span className="badge bg-amber-500/15 text-amber-800 ring-1 ring-amber-500/30">{daysLeftLabel(exit.days_left)}</span>}
              {(exit.state === 'absconded' || exit.status === 'absconded') && (
                <span className="badge bg-rose-500/15 text-rose-800 ring-1 ring-rose-500/30">LEFT · no notice served</span>
              )}
            </div>
            <dl className="mt-3 grid grid-cols-1 gap-2 text-xs sm:grid-cols-3">
              <div><dt className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Informed HR</dt><dd className="num mt-0.5 font-semibold text-navy-900">{formatDay(exit.resignation_date)}</dd></div>
              <div><dt className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Last working day</dt><dd className="num mt-0.5 font-semibold text-navy-900">{formatDay(exit.last_working_day)}</dd></div>
              <div><dt className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Notice</dt><dd className="num mt-0.5 font-semibold text-navy-900">{exit.notice_days} {exit.notice_days === 1 ? 'day' : 'days'}</dd></div>
            </dl>
            {waiting && (
              <div className="mt-3" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} aria-label="Notice period elapsed">
                <div className="h-1.5 overflow-hidden rounded-full bg-amber-200/70"><div className="h-full rounded-full bg-amber-500 transition-all" style={{ width: `${percent}%` }} /></div>
              </div>
            )}
            {exit.recorded_by_name && <p className="mt-3 text-[11px] text-slate-500">Recorded by {exit.recorded_by_name}</p>}

            {access.manage_exit && exit.status === 'open' && (
              confirmWithdraw ? (
                <div className="mt-3 flex flex-col gap-2 border-t border-amber-200 pt-3 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-xs font-semibold text-navy-900">
                    Revoke the resignation? {employee.full_name} continues with the company.
                    {interview ? ' The exit interview already started is kept on record but can no longer be changed.' : ''}
                  </p>
                  <div className="flex gap-2">
                    <button type="button" className="btn-ghost !px-3 !py-1.5 text-xs" onClick={() => setConfirmWithdraw(false)} disabled={Boolean(busy)}>Cancel</button>
                    <button type="button" className="btn-gold !px-3 !py-1.5 text-xs" onClick={withdraw} disabled={Boolean(busy)}>
                      {busy === 'withdraw' && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Yes, revoke
                    </button>
                  </div>
                </div>
              ) : (
                <div className="mt-3 flex flex-wrap gap-2 border-t border-amber-200 pt-3">
                  {!interview && (
                    <button type="button" className="btn-ghost inline-flex items-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={onChange}>
                      <Pencil className="h-3.5 w-3.5" /> Change dates
                    </button>
                  )}
                  <button type="button" className="btn-ghost inline-flex items-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={() => setConfirmWithdraw(true)}>
                    <Undo2 className="h-3.5 w-3.5" /> Revoke resignation
                  </button>
                </div>
              )
            )}

            {exit.status !== 'open' && !employee.is_active && access.deactivate && (
              <div className="mt-3 flex flex-col gap-2 border-t border-line pt-3 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-xs text-slate-500">Changed their mind? Bring them back as an employee.</p>
                <button type="button" className="btn-gold inline-flex items-center justify-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={onReinstate}>
                  <Undo2 className="h-3.5 w-3.5" /> Continue working here
                </button>
              </div>
            )}
          </div>

          {access.generate_letters && 'relieving_letter' in exit && (
            <div className="rounded-xl border border-line bg-canvas/60 p-3.5">
              <p className="flex items-center gap-1.5 text-sm font-bold text-navy-900">
                <FileText className="h-4 w-4 text-gold-600" /> Relieving letter
              </p>
              {exit.relieving_letter ? (
                <div className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <p className="min-w-0 text-xs text-slate-600">
                    <span className="font-semibold text-navy-900">{exit.relieving_letter.title}</span>
                    <span className="block truncate">
                      Dated <span className="num">{formatDay(exit.relieving_letter.letter_date)}</span>
                      {exit.relieving_letter.automatic ? ' · prepared automatically on the last working day' : ''}
                    </span>
                  </p>
                  <button type="button" className="btn-gold inline-flex items-center justify-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={() => onOpenLetter(exit.relieving_letter)}>
                    <Printer className="h-3.5 w-3.5" /> Open
                  </button>
                </div>
              ) : waiting ? (
                <p className="mt-2 flex items-center gap-1.5 text-xs text-slate-500">
                  <Lock className="h-3.5 w-3.5 shrink-0" /> Prepared automatically on the last working day, {formatDay(exit.last_working_day)}.
                </p>
              ) : (
                <div className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-xs text-slate-500">It could not be prepared automatically. Generate it here.</p>
                  <button type="button" className="btn-gold inline-flex items-center justify-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={onGenerateLetter}>
                    <FileText className="h-3.5 w-3.5" /> Generate letter
                  </button>
                </div>
              )}
            </div>
          )}

          {access.exit_interview && (
            <div className="rounded-xl border border-line bg-canvas/60 p-3.5">
              <p className="flex items-center gap-1.5 text-sm font-bold text-navy-900">
                <ClipboardList className="h-4 w-4 text-gold-600" /> Exit interview
              </p>

              {!interview && waiting && (
                <p className="mt-2 flex items-center gap-1.5 text-xs text-slate-500">
                  <Lock className="h-3.5 w-3.5" /> Opens on the last working day, {formatDay(exit.interview_available_on)}.
                </p>
              )}

              {!interview && !waiting && (
                <div className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-xs text-slate-500">Start it, then hand the screen to {employee.full_name.split(' ')[0]} to fill in.</p>
                  <button type="button" className="btn-gold inline-flex items-center justify-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={start} disabled={Boolean(busy)}>
                    {busy === 'start' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />} Start exit interview
                  </button>
                </div>
              )}

              {interview && (
                <div className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0 text-xs text-slate-600">
                    <p className="flex items-center gap-1.5 font-semibold text-navy-900">
                      {interview.status === 'final' && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />}
                      {INTERVIEW_LABEL[interview.status] || interview.status}
                    </p>
                    {interview.status === 'final' && (
                      <p className="mt-0.5 truncate">
                        {interview.finalised_by_name ? `Finalised by ${interview.finalised_by_name}` : 'Finalised'}
                        {interview.finalised_at ? ` · ${formatDay(interview.finalised_at.slice(0, 10))}` : ''}
                      </p>
                    )}
                    {interview.status !== 'final' && interview.started_by_name && (
                      <p className="mt-0.5 truncate">Started by {interview.started_by_name}</p>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {interview.status === 'final' ? (
                      <>
                        {access.manage_exit && (
                          <button type="button" className="btn-ghost inline-flex items-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={() => reopen(interview)} disabled={Boolean(busy)}>
                            {busy === 'reopen' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RotateCcw className="h-3.5 w-3.5" />} Reopen
                          </button>
                        )}
                        <button type="button" className="btn-ghost inline-flex items-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={() => onOpenPdf(interview)}>
                          <Printer className="h-3.5 w-3.5" /> Open
                        </button>
                      </>
                    ) : (
                      <button type="button" className="btn-gold inline-flex items-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={() => openKiosk(interview.id, onRefresh)}>
                        <Play className="h-3.5 w-3.5" /> Continue
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {earlier.length > 0 && (
        <div className="mt-3 space-y-2">
          <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Earlier exit interviews</p>
          {earlier.map((item) => (
            <div key={item.id} className="flex items-center justify-between gap-3 rounded-xl border border-line bg-canvas/60 px-3.5 py-3">
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-navy-900">
                  {item.status === 'final' ? 'Exit interview' : 'Exit interview, not completed'}
                </p>
                <p className="truncate text-[11px] text-slate-500">
                  {item.status === 'final' && item.finalised_at
                    ? `Finalised ${formatDay(item.finalised_at.slice(0, 10))}`
                    : item.started_at ? `Started ${formatDay(item.started_at.slice(0, 10))}` : ''}
                  {' · that resignation ended'}
                </p>
              </div>
              {item.status === 'final' && (
                <button type="button" className="btn-ghost inline-flex shrink-0 items-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={() => onOpenPdf(item)}>
                  <Printer className="h-3.5 w-3.5" /> Open
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
