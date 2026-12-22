import { useEffect, useMemo, useState } from 'react';
import { Loader2 } from 'lucide-react';
import { Footer } from '../components/Footer';
import { toast } from '../components/ui';
import { usePermission } from '../context/PermissionContext';
import { attendanceAPI } from '../services/api';

const STATUS_LABEL = {
  present: 'P',
  leave: 'L',
  week_off: 'W',
  holiday: 'H',
};
const NEXT_STATUS = {
  '': 'present',
  present: 'leave',
  leave: 'week_off',
  week_off: 'holiday',
  holiday: 'present',
};
const TONE = {
  present: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  leave: 'bg-amber-50 text-amber-700 ring-amber-200',
  week_off: 'bg-sky-50 text-sky-700 ring-sky-200',
  holiday: 'bg-slate-100 text-slate-500 ring-slate-200',
};

function currentMonth() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
}

function daysInMonth(month) {
  const [year, monthNumber] = month.split('-').map(Number);
  return new Date(year, monthNumber, 0).getDate();
}

export function Attendance() {
  const { canEdit } = usePermission();
  const canMark = canEdit('attendance');
  const [month, setMonth] = useState(currentMonth);
  const [people, setPeople] = useState([]);
  const [marks, setMarks] = useState({});
  const [state, setState] = useState('loading');
  const [error, setError] = useState('');

  const load = async (nextMonth = month) => {
    setState('loading');
    try {
      const data = await attendanceAPI.month(nextMonth);
      const nextMarks = {};
      (data.marks || []).forEach((mark) => {
        nextMarks[`${mark.employee_profile_id}-${mark.work_date}`] = mark.status;
      });
      setPeople(data.people || []);
      setMarks(nextMarks);
      setError('');
      setState('ready');
    } catch (err) {
      setError(err.message || 'Could not load attendance');
      setState('error');
    }
  };

  useEffect(() => { load(month); }, [month]);

  const days = useMemo(() => Array.from({ length: daysInMonth(month) }, (_, i) => i + 1), [month]);
  const today = new Date().toISOString().slice(0, 10);

  const markDay = async (person, day) => {
    if (!canMark) return;
    const workDate = `${month}-${String(day).padStart(2, '0')}`;
    if (workDate > today) {
      toast('Attendance cannot be marked for a future day', 'error');
      return;
    }
    const key = `${person.id}-${workDate}`;
    const status = NEXT_STATUS[marks[key] || ''];
    try {
      await attendanceAPI.mark({ employee_profile_id: person.id, work_date: workDate, status });
      setMarks((prev) => ({ ...prev, [key]: status }));
    } catch (err) {
      toast(err.message || 'Could not save attendance', 'error');
    }
  };

  return (
    <>
      <div className="page-shell">
        <div className="animate-fade-up">
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">Attendance & Leave</p>
          <h1 className="mt-1 font-display text-2xl font-semibold text-navy-900 md:text-3xl">Attendance register</h1>
          <p className="mt-1 text-sm text-slate-500">People come from the Employee Directory for this universe. Marks are saved here.</p>
        </div>

        <label className="block max-w-xs text-xs font-semibold text-slate-600">
          Month
          <input className="input-base mt-1" type="month" value={month} max={currentMonth()} onChange={(e) => setMonth(e.target.value)} />
        </label>

        {state === 'loading' && (
          <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" /> Loading the register…</p>
        )}
        {state === 'error' && <p className="text-sm font-semibold text-rose-700">{error}</p>}
        {state === 'ready' && people.length === 0 && (
          <p className="rounded-xl border border-dashed border-line bg-white px-4 py-8 text-center text-sm text-slate-500">
            No working employees in this universe yet. Add them in the Employee Directory.
          </p>
        )}
        {state === 'ready' && people.length > 0 && (
          <div className="card overflow-hidden">
            <div className="border-b border-line bg-canvas/60 px-5 py-3.5">
              <p className="text-xs font-bold text-navy-900">
                {canMark ? 'Click a day to cycle Present, Leave, Week-off, Holiday.' : 'Saved marks for this month.'}
              </p>
            </div>
            <div className="overflow-x-auto p-4">
              {people.map((person) => (
                <div key={person.id} className="mb-3 flex items-center gap-2 last:mb-0">
                  <span className="w-28 shrink-0 truncate text-xs font-bold text-navy-900 sm:w-44 md:w-56" title={`${person.full_name} · ${person.department || ''}`}>
                    {person.full_name}
                  </span>
                  <div className="flex flex-1 gap-1.5 overflow-x-auto pb-1">
                    {days.map((day) => {
                      const workDate = `${month}-${String(day).padStart(2, '0')}`;
                      const status = marks[`${person.id}-${workDate}`] || '';
                      return (
                        <button
                          key={day}
                          type="button"
                          disabled={!canMark || workDate > today}
                          onClick={() => markDay(person, day)}
                          className="shrink-0 text-center disabled:cursor-default"
                          title={status ? `${STATUS_LABEL[status]} · ${workDate}` : workDate}
                        >
                          <span className={`num flex h-7 w-7 items-center justify-center rounded-lg text-[10px] font-bold ring-1 ${status ? TONE[status] : 'bg-white text-slate-300 ring-line'}`}>
                            {status ? STATUS_LABEL[status] : '·'}
                          </span>
                          <span className="num text-[8px] text-slate-400">{day}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
      <Footer />
    </>
  );
}
