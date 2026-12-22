import { useEffect, useMemo, useRef, useState } from 'react';
import { X, Loader2, LogOut, Save } from 'lucide-react';
import { toast } from '../../components/ui';
import { exitAPI } from '../../services/api';
import {
  addDaysIso, daysBetween, describeEmployeeError, formatDay, todayIso,
} from '../../utils/employeeView';

// Same ceiling the server enforces. A longer notice is refused there as well.
const MAX_NOTICE_DAYS = 365;
// Shortcuts only: HR decides the period for each person, nothing is pre-selected.
const QUICK_NOTICE = [7, 15, 30, 45, 60, 90];

/**
 * Record a resignation, or change its dates before the exit interview starts.
 * HR gives the day the person informed them and either a number of days or the last working day;
 * the other follows. Saves through exitAPI and hands the refreshed employee to `onSaved`.
 */
export function ResignationDialog({ employee, existing = null, onClose, onSaved }) {
  const [resignedOn, setResignedOn] = useState(existing?.resignation_date || todayIso());
  const [lastDay, setLastDay] = useState(existing?.last_working_day || '');
  const [noticeText, setNoticeText] = useState(
    existing ? String(daysBetween(existing.resignation_date, existing.last_working_day)) : '',
  );
  const [saving, setSaving] = useState(false);
  const inFlight = useRef(false);
  const first = useRef(null);

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    first.current?.focus();
    return () => { document.body.style.overflow = previous; };
  }, []);
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape' && !saving) onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [saving, onClose]);

  const joined = employee.date_of_joining || '1950-01-01';
  const today = todayIso();

  const setNotice = (text) => {
    const digits = text.replace(/[^\d]/g, '').slice(0, 3);
    setNoticeText(digits);
    if (digits !== '' && resignedOn) setLastDay(addDaysIso(resignedOn, Number(digits)));
    else if (digits === '') setLastDay('');
  };
  const changeResignedOn = (value) => {
    setResignedOn(value);
    if (value && noticeText !== '') setLastDay(addDaysIso(value, Number(noticeText)));
  };
  const changeLastDay = (value) => {
    setLastDay(value);
    setNoticeText(value && resignedOn ? String(Math.max(daysBetween(resignedOn, value), 0)) : '');
  };

  const problem = useMemo(() => {
    if (!resignedOn) return 'Choose the day the person informed HR';
    if (resignedOn < joined) return 'That is before the date of joining';
    if (resignedOn > today) return 'The resignation date cannot be in the future';
    if (!lastDay) return 'Enter the notice period or choose the last working day';
    if (lastDay < resignedOn) return 'The last working day cannot be before the resignation date';
    if (daysBetween(resignedOn, lastDay) > MAX_NOTICE_DAYS) return `The notice cannot be longer than ${MAX_NOTICE_DAYS} days`;
    return '';
  }, [resignedOn, lastDay, joined, today]);

  const submit = async (e) => {
    e.preventDefault();
    if (inFlight.current) return;
    if (problem) return toast(problem, 'error');
    inFlight.current = true;
    setSaving(true);
    try {
      const body = { resignation_date: resignedOn, last_working_day: lastDay };
      const saved = existing ? await exitAPI.update(employee.id, body) : await exitAPI.record(employee.id, body);
      toast(existing ? 'Notice period updated' : `Resignation recorded for ${saved.full_name}`);
      onSaved(saved);
    } catch (err) {
      toast(describeEmployeeError(err), 'error');
    } finally {
      inFlight.current = false;
      setSaving(false);
    }
  };

  const notice = lastDay && resignedOn && !problem ? daysBetween(resignedOn, lastDay) : null;

  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center sm:items-center sm:p-4" role="dialog" aria-modal="true" aria-label="Resignation">
      <button type="button" aria-label="Close" className="absolute inset-0 bg-navy-900/50 backdrop-blur-[1px]" onClick={() => !saving && onClose()} />
      <form onSubmit={submit} noValidate className="relative flex max-h-[95vh] w-full max-w-lg animate-fade-up flex-col overflow-hidden rounded-t-2xl bg-white shadow-2xl sm:rounded-2xl">
        <div className="flex shrink-0 items-center justify-between gap-3 bg-navy-900 px-5 py-4 sm:px-7">
          <div className="flex min-w-0 items-center gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gold-500/15 text-gold-400"><LogOut className="h-4 w-4" /></span>
            <div className="min-w-0">
              <h2 className="truncate font-display text-base font-semibold text-white sm:text-lg">{existing ? 'Change notice period' : 'Record resignation'}</h2>
              <p className="truncate text-[11px] text-slate-300">{employee.full_name}</p>
            </div>
          </div>
          <button type="button" onClick={onClose} disabled={saving} aria-label="Close" className="rounded-lg p-2 text-slate-300 transition hover:bg-white/10 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-5 py-5 sm:px-7">
          <label className="block">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Day they informed HR <span className="text-rose-500">*</span></span>
            <input
              ref={first}
              type="date"
              className="input-base num mt-1"
              value={resignedOn}
              min={joined}
              max={today}
              onChange={(e) => changeResignedOn(e.target.value)}
            />
          </label>

          <div>
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Notice period (days) <span className="text-rose-500">*</span></span>
            <input
              className="input-base num mt-1"
              inputMode="numeric"
              autoComplete="off"
              value={noticeText}
              onChange={(e) => setNotice(e.target.value)}
              placeholder="e.g. 15"
              aria-label="Notice period in days"
            />
            <div className="mt-2 flex flex-wrap gap-1.5">
              {QUICK_NOTICE.map((n) => (
                <button
                  key={n}
                  type="button"
                  onClick={() => setNotice(String(n))}
                  className={`rounded-full px-3 py-1 text-xs font-semibold transition-all ${
                    noticeText === String(n) ? 'bg-navy-900 text-gold-400' : 'border border-line bg-canvas text-slate-500 hover:border-gold-500/50 hover:text-navy-900'
                  }`}
                >
                  {n} days
                </button>
              ))}
            </div>
          </div>

          <label className="block rounded-xl border border-gold-500/40 bg-gold-500/5 p-3.5">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Last working day <span className="text-rose-500">*</span></span>
            <input
              type="date"
              className="input-base num mt-1"
              value={lastDay}
              min={resignedOn || joined}
              max={resignedOn ? addDaysIso(resignedOn, MAX_NOTICE_DAYS) : undefined}
              onChange={(e) => changeLastDay(e.target.value)}
            />
            <span className="mt-1.5 block text-[11px] text-slate-500">
              {notice !== null
                ? `${notice} ${notice === 1 ? 'day' : 'days'} of notice. The exit interview opens on ${formatDay(lastDay)}.`
                : 'Choose a date, or enter the notice period above and this fills in.'}
            </span>
          </label>
        </div>

        <div className="flex shrink-0 flex-col-reverse gap-2 border-t border-line bg-canvas/60 px-5 py-3.5 sm:flex-row sm:justify-end sm:px-7">
          <button type="button" className="btn-ghost" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="submit" className="btn-gold inline-flex items-center justify-center gap-1.5" disabled={saving}>
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
            {existing ? 'Save changes' : 'Record resignation'}
          </button>
        </div>
      </form>
    </div>
  );
}
