import { useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  UserPlus, MessagesSquare, Hourglass, Rocket, TrendingUp, TrendingDown, Minus, ArrowRight,
  FileCheck2, ShieldCheck, BadgeCheck, Users, Lock, Loader2, AlertCircle, RefreshCw, Clock,
} from 'lucide-react';
import { Sparkline } from '../components/ui';
import { Footer } from '../components/Footer';
import { OrgTreeCard } from '../components/OrgTreeCard';
import { PermissionContext } from '../context/PermissionContext';
import { useAuth } from '../context/AuthContext';
import { dashboardAPI } from '../services/api';
import { formatDay } from '../utils/employeeView';

// Bars cycle through these; departments come from the directory, so there is no fixed list
const BAR_COLORS = ['bg-navy-900', 'bg-gold-500', 'bg-emerald-500', 'bg-sky-500', 'bg-violet-500', 'bg-rose-400', 'bg-slate-400'];
const FUNNEL_COLORS = ['bg-navy-900', 'bg-navy-800', 'bg-gold-500', 'bg-gradient-to-r from-emerald-600 to-emerald-400'];

const parseDay = (iso) => {
  const [y, m, d] = String(iso).split('-').map(Number);
  return new Date(y, m - 1, d);
};

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 17) return 'Good afternoon';
  return 'Good evening';
}

/** "+3 vs last Monday" style comparison with the same weekday a week earlier. */
function Delta({ now, before, weekday }) {
  const diff = now - before;
  const tone = diff > 0
    ? 'bg-emerald-50 text-emerald-700 ring-emerald-100'
    : diff < 0 ? 'bg-rose-50 text-rose-700 ring-rose-100' : 'bg-slate-50 text-slate-600 ring-slate-200';
  const Icon = diff > 0 ? TrendingUp : diff < 0 ? TrendingDown : Minus;
  return (
    <p className={`mt-2 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ${tone}`}>
      <Icon className="h-3 w-3" />
      {diff === 0 ? `Same as last ${weekday}` : `${diff > 0 ? '+' : '−'}${Math.abs(diff)} vs last ${weekday}`}
    </p>
  );
}

function KpiCard({ icon: Icon, label, value, note, spark, delay, children }) {
  return (
    <div className="card card-hover animate-fade-up relative overflow-hidden p-5" style={{ animationDelay: `${delay}ms` }}>
      <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-gold-400 via-gold-500 to-gold-600 opacity-80" />
      <div className="flex items-start justify-between gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-navy-900 to-navy-700 text-gold-400 shadow-card">
          <Icon className="h-5 w-5" />
        </div>
        {spark && spark.length > 1 && <Sparkline points={spark} className="h-8 w-24" />}
      </div>
      <p className="num mt-4 text-3xl font-bold tracking-tight text-navy-900">{value}</p>
      <p className="mt-1 text-xs font-medium text-slate-500">{label}</p>
      {note && <p className="mt-1 text-[11px] text-slate-400">{note}</p>}
      {children}
    </div>
  );
}

function NotTracked({ icon: Icon, title, note, delay }) {
  return (
    <div className="card animate-fade-up flex items-center gap-4 p-5" style={{ animationDelay: `${delay}ms` }}>
      <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-400">
        <Icon className="h-5 w-5" />
      </div>
      <div className="min-w-0">
        <p className="text-xl font-bold text-slate-300">—</p>
        <p className="text-xs font-semibold text-navy-800">{title}</p>
        <p className="text-[11px] text-slate-500">{note}</p>
      </div>
    </div>
  );
}

export function Dashboard({ onNavigate, onOpenEval }) {
  const [data, setData] = useState(null);
  const [state, setState] = useState('loading'); // loading | ready | error
  const [error, setError] = useState('');
  const [showOrgTree, setShowOrgTree] = useState(false);
  const { canView } = useContext(PermissionContext);
  const { user } = useAuth();

  const canAccessOrgTree = useMemo(() => canView('organizationTree'), [canView]);
  const canOpenSheet = canView('evaluation');
  const pipelineScreen = canView('recruitment') ? 'recruitment' : canOpenSheet ? 'evaluation' : null;

  const load = useCallback(() => {
    let cancelled = false;
    setState('loading');
    setError('');
    dashboardAPI
      .get()
      .then((result) => {
        if (cancelled) return;
        setData(result);
        setState('ready');
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err.message || 'Could not load the dashboard');
        setState('error');
      });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => load(), [load]);

  const today = data ? parseDay(data.today) : new Date();
  const weekday = today.toLocaleDateString('en-IN', { weekday: 'long' });
  const dateLine = today.toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
  const firstName = (user?.full_name || user?.username || '').trim().split(/\s+/)[0];

  const hiring = data?.hiring;
  const actions = data?.actions;
  const headcount = data?.headcount;
  const letters = data?.letters;

  const funnel = useMemo(() => {
    if (!hiring) return [];
    const f = hiring.funnel;
    const steps = [['Walked in', f.walked_in], ['Interviewed', f.interviewed], ['Selected', f.selected], ['Joined', f.joined]];
    return steps.map(([stage, value]) => ({ stage, value, pct: f.walked_in ? (value / f.walked_in) * 100 : 0 }));
  }, [hiring]);

  const departments = useMemo(() => {
    if (!headcount) return [];
    return headcount.departments.map((d, i) => ({
      ...d,
      color: BAR_COLORS[i % BAR_COLORS.length],
      pct: headcount.total ? Math.round((d.count / headcount.total) * 100) : 0,
    }));
  }, [headcount]);

  const openCandidate = (item) => {
    if (canOpenSheet && onOpenEval) onOpenEval({ id: item.id });
    else if (pipelineScreen) onNavigate(pipelineScreen);
  };

  const nothingToShow = data && !hiring && !actions && !headcount;

  return (
    <>
      <div className="page-shell space-y-6">
        {/* Page heading */}
        <div className="animate-fade-up flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">
              {data?.business_unit_label ? `${data.business_unit_label} HR Dashboard` : 'Executive HR Dashboard'}
            </p>
            <h1 className="mt-1 break-words font-display text-2xl font-semibold text-navy-900 sm:text-3xl md:text-4xl">
              {greeting()}{firstName ? `, ${firstName}` : ''}
            </h1>
            <div className="title-rule" />
            <p className="mt-3 text-sm text-slate-500">
              {dateLine}{data?.company_name ? ` · ${data.company_name}` : ''}
            </p>
          </div>
          <div className="flex w-full shrink-0 flex-col gap-2 sm:mt-2 sm:w-auto sm:flex-row">
            {state === 'ready' && (
              <button type="button" onClick={load} className="btn-ghost inline-flex items-center justify-center gap-1.5 text-xs">
                <RefreshCw className="h-3.5 w-3.5" /> Refresh
              </button>
            )}
            {canAccessOrgTree ? (
              <button
                type="button"
                onClick={() => setShowOrgTree(true)}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-navy-900 to-navy-800 px-4 py-2 text-xs font-semibold text-white shadow-card transition-all hover:from-navy-800 hover:to-navy-700 hover:shadow-lift"
              >
                <Users className="h-4 w-4" />
                <span>Organization Tree</span>
              </button>
            ) : (
              <button
                type="button"
                disabled
                title="You don't have permission to view Organization Tree"
                className="inline-flex cursor-not-allowed items-center justify-center gap-2 rounded-lg bg-slate-200 px-4 py-2 text-xs font-semibold text-slate-500 opacity-60"
              >
                <Lock className="h-4 w-4" />
                <span>Organization Tree</span>
              </button>
            )}
          </div>
        </div>

        {state === 'loading' && (
          <p className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading the dashboard…
          </p>
        )}

        {state === 'error' && (
          <div className="card space-y-3 p-8 text-center">
            <AlertCircle className="mx-auto h-8 w-8 text-rose-500" />
            <p className="text-sm font-semibold text-navy-900">{error}</p>
            <button type="button" className="btn-ghost inline-flex items-center gap-1.5" onClick={load}>
              <RefreshCw className="h-3.5 w-3.5" /> Try again
            </button>
          </div>
        )}

        {state === 'ready' && nothingToShow && (
          <div className="card p-10 text-center">
            <Lock className="mx-auto h-8 w-8 text-slate-300" />
            <p className="mt-3 text-sm font-semibold text-navy-900">No dashboard figures for your role yet</p>
            <p className="mt-1 text-xs text-slate-500">Ask your administrator for access to Recruitment, Daily HR Reports or the Employee Directory.</p>
          </div>
        )}

        {/* KPI cards */}
        {state === 'ready' && hiring && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard icon={UserPlus} label="Today's walk-ins" value={hiring.walkins.today} spark={hiring.walkins.series} delay={0}>
              <Delta now={hiring.walkins.today} before={hiring.walkins.same_day_last_week} weekday={weekday} />
            </KpiCard>
            <KpiCard icon={MessagesSquare} label="Interviews conducted today" value={hiring.interviews.today} spark={hiring.interviews.series} delay={60}>
              <Delta now={hiring.interviews.today} before={hiring.interviews.same_day_last_week} weekday={weekday} />
            </KpiCard>
            <KpiCard
              icon={Hourglass}
              label="Waiting for a decision"
              value={hiring.waiting.total}
              note={`${hiring.waiting.unallocated} to allocate · ${hiring.waiting.with_interviewer} with interviewers · ${hiring.waiting.final_review} at final HR`}
              delay={120}
            />
            <KpiCard
              icon={Rocket}
              label="Upcoming joiners"
              value={hiring.joining.upcoming}
              note={[
                hiring.joining.next_date ? `Next joins ${formatDay(hiring.joining.next_date)}` : 'No joining dates ahead',
                hiring.joining.without_date ? `${hiring.joining.without_date} selected without a joining date` : '',
              ].filter(Boolean).join(' · ')}
              delay={180}
            />
          </div>
        )}

        {/* Funnel and headcount */}
        {state === 'ready' && (hiring || headcount) && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
            {hiring && (
              <div className={`card animate-fade-up p-5 sm:p-6 ${headcount ? 'lg:col-span-3' : 'lg:col-span-5'}`} style={{ animationDelay: '120ms' }}>
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h2 className="text-base font-bold text-navy-900">Hiring Funnel</h2>
                    <p className="mt-0.5 text-xs text-slate-500">
                      People who walked in during {hiring.funnel.month} and how far they have got
                    </p>
                  </div>
                  <span className="badge shrink-0 bg-gold-500/10 text-gold-700">Live</span>
                </div>
                {hiring.funnel.walked_in === 0 ? (
                  <p className="py-12 text-center text-sm text-slate-500">No walk-ins logged in {hiring.funnel.month} yet.</p>
                ) : (
                  <div className="mt-6 space-y-4">
                    {funnel.map((f, i) => (
                      <div key={f.stage}>
                        <div className="mb-1.5 flex items-center justify-between text-xs">
                          <span className="font-semibold text-navy-800">{f.stage}</span>
                          <span className="num font-bold text-navy-900">{f.value}</span>
                        </div>
                        <div className="h-9 w-full overflow-hidden rounded-xl bg-canvas ring-1 ring-line">
                          <div
                            className={`flex h-full items-center justify-end rounded-xl pr-3 transition-all duration-1000 ease-out ${FUNNEL_COLORS[i]}`}
                            style={{ width: `${Math.max(f.pct, f.value ? 8 : 0)}%` }}
                          >
                            {f.value > 0 && (
                              <span className={`text-[10px] font-bold ${i === 0 ? 'text-gold-400' : 'text-white/90'}`}>{Math.round(f.pct)}%</span>
                            )}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {headcount && (
              <div className={`card animate-fade-up p-5 sm:p-6 ${hiring ? 'lg:col-span-2' : 'lg:col-span-5'}`} style={{ animationDelay: '180ms' }}>
                <h2 className="text-base font-bold text-navy-900">Headcount by Department</h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  {headcount.total} active {headcount.total === 1 ? 'employee' : 'employees'}
                  {departments.length ? ` across ${departments.length} ${departments.length === 1 ? 'department' : 'departments'}` : ''}
                </p>
                {departments.length === 0 ? (
                  <p className="py-12 text-center text-sm text-slate-500">No one in the Employee Directory yet.</p>
                ) : (
                  <div className="mt-6 space-y-4">
                    {departments.map((d) => (
                      <div key={d.department} className="flex items-center gap-3">
                        <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${d.color}`} />
                        <span className="w-28 shrink-0 truncate text-xs font-semibold text-navy-800 sm:w-36" title={d.department}>{d.department}</span>
                        <div className="h-2 flex-1 overflow-hidden rounded-full bg-canvas ring-1 ring-line">
                          <div className={`h-full rounded-full transition-all duration-700 ${d.color}`} style={{ width: `${d.pct}%` }} />
                        </div>
                        <span className="num w-8 text-right text-xs font-bold text-navy-900">{d.count}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* Action required */}
        {state === 'ready' && actions && (
          <div className="card animate-fade-up p-5 sm:p-6" style={{ animationDelay: '240ms' }}>
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <h2 className="text-base font-bold text-navy-900">Action Required</h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  {actions.total === 0
                    ? 'Nobody is waiting on a decision'
                    : `${actions.total} ${actions.total === 1 ? 'candidate is' : 'candidates are'} waiting on a decision · longest waiting first`}
                </p>
              </div>
              {pipelineScreen && (
                <button type="button" onClick={() => onNavigate(pipelineScreen)} className="btn-ghost inline-flex items-center justify-center gap-1.5 text-xs">
                  {pipelineScreen === 'recruitment' ? 'Open pipeline' : 'Open my interviews'} <ArrowRight className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
            {actions.items.length === 0 ? (
              <div className="flex flex-col items-center gap-2 py-10 text-center">
                <BadgeCheck className="h-10 w-10 text-emerald-500" />
                <p className="text-sm font-semibold text-navy-900">All caught up</p>
                <p className="text-xs text-slate-500">New walk-ins and interview rounds will appear here.</p>
              </div>
            ) : (
              <div className="mt-5 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                {actions.items.map((item) => (
                  <div
                    key={item.id}
                    className="flex flex-col rounded-2xl border border-line bg-canvas/60 p-4 transition-all duration-300 hover:-translate-y-0.5 hover:border-gold-500/50 hover:shadow-lift"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className={`badge ring-1 ${item.for_me ? 'bg-gold-500/10 text-gold-700 ring-gold-500/30' : 'bg-amber-50 text-amber-700 ring-amber-200'}`}>
                        <Clock className="h-3 w-3" /> {item.for_me ? 'Waiting on you' : 'Waiting'}
                      </span>
                      {item.reference_no && <span className="num truncate text-[11px] font-semibold text-slate-400">{item.reference_no}</span>}
                    </div>
                    <p className="mt-3 break-words text-sm font-bold text-navy-900">{item.full_name}</p>
                    <p className="truncate text-xs text-slate-500">
                      {[item.position, item.department].filter(Boolean).join(' · ') || 'Position not set'}
                    </p>
                    <p className="mt-3 flex items-start gap-2 text-[11px] text-slate-600">
                      <FileCheck2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold-600" />
                      <span>{item.status}</span>
                    </p>
                    {item.walked_in_on && (
                      <p className="num mt-1 text-[11px] text-slate-400">Walked in {formatDay(item.walked_in_on)}</p>
                    )}
                    {(canOpenSheet || pipelineScreen) && (
                      <button
                        type="button"
                        onClick={() => openCandidate(item)}
                        className="mt-4 rounded-xl bg-navy-900 px-3 py-2 text-xs font-semibold text-white transition-all hover:bg-navy-800 hover:shadow-lift"
                      >
                        {canOpenSheet ? 'Open evaluation sheet' : 'View in pipeline'}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
            {actions.total > actions.items.length && pipelineScreen && (
              <p className="mt-4 text-center text-xs text-slate-500">
                {actions.total - actions.items.length} more waiting.{' '}
                <button type="button" className="font-semibold text-gold-700 hover:underline" onClick={() => onNavigate(pipelineScreen)}>
                  See all
                </button>
              </p>
            )}
          </div>
        )}

        {/* Documents strip */}
        {state === 'ready' && (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {letters ? (
              <div className="card card-hover animate-fade-up flex items-center gap-4 p-5" style={{ animationDelay: '300ms' }}>
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gold-500/10 text-gold-600">
                  <FileCheck2 className="h-5 w-5" />
                </div>
                <div className="min-w-0">
                  <p className="num text-xl font-bold text-navy-900">{letters.issued}</p>
                  <p className="text-xs font-semibold text-navy-800">Letters Released</p>
                  <p className="text-[11px] text-slate-500">Generated in {letters.month}</p>
                </div>
              </div>
            ) : (
              <NotTracked icon={FileCheck2} title="Letters Released" note="Needs the Generate letters permission" delay={300} />
            )}
            <NotTracked icon={ShieldCheck} title="Policy Compliance" note="Not tracked yet" delay={360} />
            <NotTracked icon={BadgeCheck} title="Background Verification" note="Not tracked yet" delay={420} />
          </div>
        )}
      </div>
      <Footer />

      {canAccessOrgTree && (
        <OrgTreeCard isOpen={showOrgTree} onClose={() => setShowOrgTree(false)} />
      )}
    </>
  );
}
