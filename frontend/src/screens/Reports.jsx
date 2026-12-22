import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle, CalendarDays, Download, FileSpreadsheet, Info, Loader2, RefreshCw, TrendingUp,
} from 'lucide-react';
import { Footer } from '../components/Footer';
import { toast } from '../components/ui';
import { reportsAPI } from '../services/api';

const TABS = [
  ['recruitment', 'Recruitment Summary', 'Recruitment'],
  ['onboarding', 'Department-Wise Onboarding', 'Onboarding'],
];

const DEFINITIONS = {
  recruitment: [
    ['Walk-ins', 'candidates logged that day'],
    ['Interviews', 'interview rounds finished that day'],
    ['Selected / Rejected', 'decisions recorded that day'],
    ['Joined', 'selected candidates whose joining date was that day'],
  ],
  onboarding: [
    ['Each department', 'selected candidates who joined that day'],
    ['Columns', 'your active departments from Department Management'],
    ['LEFT', 'notice completed or absconded — counted on last working day'],
  ],
};

/** 'YYYY-MM-DD' -> '01-Nov-26' without timezone shifts */
function dayLabel(iso) {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(y, m - 1, d)
    .toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: '2-digit' })
    .replace(/ /g, '-');
}

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Cell({ value, show, className = '' }) {
  return <td className={`td-cell num ${className}`}>{show ? value : '—'}</td>;
}

export function Reports() {
  const [tab, setTab] = useState('recruitment');
  const [months, setMonths] = useState([]);
  const [month, setMonth] = useState('');
  const [report, setReport] = useState(null); // { tab, month, data }
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);
  const [reloadTick, setReloadTick] = useState(0);

  // ---- Months that have data ----
  useEffect(() => {
    let cancelled = false;
    const guessed = new Date();
    const guessedMonth = `${guessed.getFullYear()}-${String(guessed.getMonth() + 1).padStart(2, '0')}`;
    const monthRequest = reportsAPI.getMonths();
    const firstReport = tab === 'recruitment'
      ? reportsAPI.getRecruitment(guessedMonth)
      : reportsAPI.getOnboarding(guessedMonth);

    Promise.all([monthRequest, firstReport.catch(() => null)])
      .then(([res, early]) => {
        if (cancelled) return;
        const current = res.current || '';
        setMonths(res.months || []);
        setMonth((m) => m || current);
        if (early && current === guessedMonth && !month) {
          setReport({ tab, month: current, data: early });
          setLoading(false);
        }
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err.message || 'Could not load the report months');
        setLoading(false);
      });
    return () => { cancelled = true; };
    // tab is read once for the first paint; the selected-report effect follows later tab changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reloadTick]);

  // ---- The selected report (latest request wins) ----
  const latestRequest = useRef(0);
  const load = useCallback(async () => {
    if (!month) return;
    const requestId = ++latestRequest.current;
    setLoading(true);
    setError('');
    try {
      const data = tab === 'recruitment'
        ? await reportsAPI.getRecruitment(month)
        : await reportsAPI.getOnboarding(month);
      if (requestId !== latestRequest.current) return;
      setReport({ tab, month, data });
    } catch (err) {
      if (requestId !== latestRequest.current) return;
      setError(err.message || 'Could not load the report');
    } finally {
      if (requestId === latestRequest.current) setLoading(false);
    }
  }, [tab, month]);

  useEffect(() => {
    load();
  }, [load]);

  const data = report && report.tab === tab && report.month === month ? report.data : null;

  const exportSheet = async () => {
    if (exporting || !month) return;
    setExporting(true);
    try {
      const { blob, filename } = await reportsAPI.exportSheet(tab, month);
      saveBlob(blob, filename || `${tab}-report-${month}.xlsx`);
      toast('Excel sheet downloaded');
    } catch (err) {
      toast(err.message || 'Could not export the report', 'error');
    } finally {
      setExporting(false);
    }
  };

  const retry = () => {
    if (months.length === 0) setReloadTick((n) => n + 1);
    else load();
  };

  return (
    <>
      <div className="page-shell">
        <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div className="animate-fade-up min-w-0">
            <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">Automated Daily Reports</p>
            <h1 className="mt-1 font-display text-xl font-semibold text-navy-900 sm:text-2xl md:text-3xl">Recruitment & Onboarding Trackers</h1>
            <p className="mt-1 text-sm text-slate-500">Built live from the hiring pipeline — replaces the manual Excel sheet.</p>
          </div>
          <div className="flex animate-fade-up flex-col gap-2.5 sm:flex-row sm:items-center" style={{ animationDelay: '60ms' }}>
            <label className="flex items-center gap-2 rounded-xl border border-line bg-white px-3.5 py-2.5 shadow-card">
              <CalendarDays className="h-4 w-4 shrink-0 text-slate-400" />
              <select
                value={month}
                onChange={(e) => setMonth(e.target.value)}
                disabled={months.length === 0}
                className="w-full bg-transparent text-sm font-semibold text-navy-900 focus:outline-none"
                aria-label="Report month"
              >
                {months.length === 0 && <option value="">Loading…</option>}
                {months.map((m) => (
                  <option key={m.value} value={m.value}>{m.label}</option>
                ))}
              </select>
            </label>
            <button
              onClick={exportSheet}
              disabled={exporting || !data}
              className="btn-gold w-full justify-center disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto"
            >
              {exporting ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileSpreadsheet className="h-4 w-4" />}
              <span className="sm:hidden">{exporting ? 'Preparing…' : 'Export'}</span>
              <span className="hidden sm:inline">{exporting ? 'Preparing sheet…' : 'Export to Excel (.xlsx)'}</span>
            </button>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex animate-fade-up gap-1 overflow-x-auto rounded-xl border border-line bg-white p-1 shadow-card" style={{ animationDelay: '100ms' }}>
          {TABS.map(([v, label, short]) => (
            <button
              key={v}
              onClick={() => setTab(v)}
              className={`shrink-0 flex-1 rounded-lg px-3 py-2.5 text-xs font-bold transition-all sm:flex-none sm:px-6 ${
                tab === v ? 'bg-navy-900 text-white shadow-card' : 'text-slate-500 hover:text-navy-900'
              }`}
            >
              <span className="sm:hidden">{short}</span>
              <span className="hidden sm:inline">{label}</span>
            </button>
          ))}
        </div>

        {error && (
          <div className="card animate-fade-up flex flex-col items-center gap-3 p-8 text-center">
            <AlertCircle className="h-9 w-9 text-rose-400" />
            <p className="text-sm font-semibold text-navy-900">{error}</p>
            <button onClick={retry} className="btn-gold">
              <RefreshCw className="h-4 w-4" /> Try again
            </button>
          </div>
        )}

        {!error && !data && (
          <div className="card flex items-center justify-center gap-3 p-10 text-sm font-medium text-slate-500">
            <Loader2 className="h-5 w-5 animate-spin text-gold-600" /> Building the report…
          </div>
        )}

        {!error && data && tab === 'recruitment' && <RecruitmentTable data={data} refreshing={loading} />}
        {!error && data && tab === 'onboarding' && <OnboardingTable data={data} refreshing={loading} />}

        {!error && data && (
          <div className="flex flex-col gap-2 text-[11px] text-slate-500">
            <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <Info className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              {DEFINITIONS[tab].map(([term, meaning]) => (
                <span key={term}><span className="font-semibold text-navy-800">{term}:</span> {meaning}</span>
              ))}
            </p>
            <p className="flex items-center gap-2 text-slate-400">
              <Download className="h-3.5 w-3.5 shrink-0" />
              Days follow {data.timezone} time. Exports include the monthly total row and open directly in Excel or Google Sheets.
            </p>
          </div>
        )}
      </div>
      <Footer />
    </>
  );
}

function TableCard({ title, badge, refreshing, children }) {
  return (
    <div className="card animate-fade-up overflow-hidden" style={{ animationDelay: '140ms' }}>
      <div className="flex flex-col gap-2 border-b border-line bg-canvas/60 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between sm:px-5">
        <p className="flex items-center gap-2 text-xs font-bold text-navy-900">
          {title}
          {refreshing && <Loader2 className="h-3.5 w-3.5 animate-spin text-gold-600" />}
        </p>
        {badge}
      </div>
      {children}
    </div>
  );
}

function RecruitmentTable({ data, refreshing }) {
  const keys = data.columns.map((c) => c.key);
  const tone = { selected: 'font-semibold text-emerald-600', rejected: 'text-rose-600', joined: 'font-bold' };
  const totalTone = { selected: 'text-emerald-700', rejected: 'text-rose-700' };
  return (
    <TableCard
      title={`Daily Recruitment Summary — ${data.label}`}
      refreshing={refreshing}
      badge={(
        <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] font-semibold">
          <span className="flex items-center gap-1.5 text-emerald-600">
            <TrendingUp className="h-3.5 w-3.5 shrink-0" /> {data.totals.joined} joined of {data.totals.walkins} walk-ins
          </span>
          {data.upcoming_joins > 0 && <span className="text-gold-700">{data.upcoming_joins} more due to join this month</span>}
        </span>
      )}
    >
      <div className="table-scroll max-h-[560px]">
        <table className="w-full min-w-[680px]">
          <thead className="sticky top-0 z-10 bg-navy-900 text-white shadow-card">
            <tr>
              {['Date', ...data.columns.map((c) => c.label)].map((h) => (
                <th key={h} className="px-4 py-3 text-left text-[11px] font-bold uppercase tracking-wider text-gold-400">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-line/70">
            {data.days.map((r, i) => {
              const active = !r.future && keys.some((k) => r[k] > 0);
              return (
                <tr key={r.date} className={i % 2 ? 'bg-canvas/50' : ''}>
                  <td className={`td-cell num font-semibold ${active ? 'text-navy-900' : 'text-slate-400'}`}>{dayLabel(r.date)}</td>
                  {keys.map((k) => <Cell key={k} value={r[k]} show={active} className={tone[k] || ''} />)}
                </tr>
              );
            })}
            <tr className="sticky bottom-0 bg-gold-500/10 shadow-[0_-4px_12px_rgba(15,23,42,0.06)] backdrop-blur">
              <td className="td-cell font-bold text-navy-900">Monthly Total</td>
              {keys.map((k) => (
                <td key={k} className={`td-cell num font-bold ${totalTone[k] || 'text-navy-900'}`}>{data.totals[k]}</td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </TableCard>
  );
}

function OnboardingTable({ data, refreshing }) {
  const depts = data.departments;
  return (
    <>
      <TableCard
        title={`Department-Wise Onboarding — ${data.label}`}
        refreshing={refreshing}
        badge={(
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] font-semibold">
            <span className="text-emerald-600">{data.totals.total} joined this month</span>
            {data.upcoming_joins > 0 && <span className="text-gold-700">{data.upcoming_joins} more due to join</span>}
            {data.exits_tracked && (
              <span className="text-rose-700">{data.totals.left ?? 0} left this month</span>
            )}
          </span>
        )}
      >
        {depts.length === 0 && (
          <p className="border-b border-line bg-amber-50 px-4 py-2.5 text-[11px] text-amber-800 sm:px-5">
            No departments yet. Add them from Team Management → Manage Departments to get a column per department.
          </p>
        )}
        <div className="table-scroll max-h-[560px]">
          <table className="w-full" style={{ minWidth: `${Math.max(480, 160 + (depts.length + 2) * 130)}px` }}>
            <thead className="sticky top-0 z-10 bg-navy-900 text-white shadow-card">
              <tr>
                {['Date', ...depts, 'Total', 'LEFT'].map((h) => (
                  <th key={h} className="px-4 py-3 text-left text-[11px] font-bold uppercase tracking-wider text-gold-400">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line/70">
              {data.days.map((r, i) => {
                const active = !r.future && (r.total > 0 || (r.left || 0) > 0);
                return (
                  <tr key={r.date} className={i % 2 ? 'bg-canvas/50' : ''}>
                    <td className={`td-cell num font-semibold ${active ? 'text-navy-900' : 'text-slate-400'}`}>{dayLabel(r.date)}</td>
                    {depts.map((d) => <Cell key={d} value={r.counts[d]} show={active} />)}
                    <Cell value={r.total} show={active} className="font-bold text-navy-900" />
                    <Cell value={r.left ?? 0} show={active} className="font-bold text-rose-700" />
                  </tr>
                );
              })}
              <tr className="sticky bottom-0 bg-gold-500/10 shadow-[0_-4px_12px_rgba(15,23,42,0.06)] backdrop-blur">
                <td className="td-cell font-bold text-navy-900">Monthly Total</td>
                {depts.map((d) => <td key={d} className="td-cell num font-bold">{data.totals.counts[d]}</td>)}
                <td className="td-cell num font-extrabold text-navy-900">{data.totals.total}</td>
                <td className="td-cell num font-extrabold text-rose-700">{data.totals.left ?? 0}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </TableCard>
      {data.exits_tracked && (
        <p className="flex items-start gap-2 rounded-xl border border-line bg-white px-4 py-3 text-[11px] text-slate-500 shadow-card">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
          LEFT counts people whose last working day falls on that date — notice completed, or marked absconded.
        </p>
      )}
    </>
  );
}
