import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Search, LayoutGrid, Table2, FileText, Phone, CalendarDays, X, Star,
  StarHalf, Wallet, ChevronRight, Columns3, Plus, Loader2, RefreshCw,
  AlertCircle, UserPlus, Hash, UserRound,
} from 'lucide-react';
import { Footer } from '../components/Footer';
import {
  STAGES, inr, ratingTone, stageTone,
} from '../data/types';
import { DECISION_LABELS } from '../data/rounds';
import { EmptyHint, toast } from '../components/ui';
import { useDepartments } from '../hooks/useDepartments';
import { recruitmentAPI } from '../services/api';
import { toCandidateView, initials, openResume } from '../utils/candidateView';

const PAGE_SIZE = 200;
const stageLabel = (id) => STAGES.find((s) => s.id === id)?.label ?? id;

/** "With Ravi · Round 2" for candidates in an interview round */
const withWhom = (c) => (c.stage === 'interviewing' && c.assignedToName
  ? `With ${c.assignedToName} · Round ${c.currentRound}`
  : '');

export function Ats({
  onOpenCandidate,
  onLogWalkIn,
  refreshToken,
}) {
  const [view, setView] = useState('board');
  const [q, setQ] = useState('');
  const [debouncedQ, setDebouncedQ] = useState('');
  const [dept, setDept] = useState('All');
  const [rating, setRating] = useState(0);

  const [cands, setCands] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Department filter chips come from the managed Departments table
  const { departments, fetchDepartments } = useDepartments();
  useEffect(() => {
    fetchDepartments(false);
  }, [fetchDepartments]);
  const deptOptions = useMemo(
    () => ['All', ...(departments || []).filter((d) => d.is_active !== false).map((d) => d.department_name).filter(Boolean)],
    [departments],
  );

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(q.trim()), 300);
    return () => clearTimeout(t);
  }, [q]);

  // Always show the latest request only (typing fast must not let an old response overwrite a new one)
  const latestRequest = useRef(0);
  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setLoading(true);
    setError('');
    try {
      const res = await recruitmentAPI.listCandidates({
        search: debouncedQ || undefined,
        department: dept === 'All' ? undefined : dept,
        limit: PAGE_SIZE,
      });
      if (requestId !== latestRequest.current) return;
      setCands((res.items || []).map(toCandidateView));
      setTotal(res.total ?? 0);
    } catch (err) {
      if (requestId !== latestRequest.current) return;
      setError(err.message || 'Could not load candidates');
    } finally {
      if (requestId === latestRequest.current) setLoading(false);
    }
  }, [debouncedQ, dept]);

  useEffect(() => {
    load();
  }, [load, refreshToken]);

  const filtered = useMemo(
    () => cands.filter((c) => rating === 0 || (c.rating ?? 0) >= rating),
    [cands, rating],
  );

  const noFilters = !debouncedQ && dept === 'All' && rating === 0;
  const isEmpty = !loading && !error && total === 0 && noFilters;

  return (
    <>
      <div className="page-shell">
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div className="animate-fade-up min-w-0">
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">Recruitment & Walk-Ins</p>
          <h1 className="mt-1 font-display text-xl font-semibold text-navy-900 sm:text-2xl md:text-3xl">Candidate Pipeline</h1>
          <p className="mt-1 text-sm text-slate-500">Every walk-in, digitally tracked — no more paper resumes.</p>
        </div>
        <div className="flex animate-fade-up flex-wrap items-center gap-2 sm:gap-3" style={{ animationDelay: '60ms' }}>
          {onLogWalkIn && (
            <button onClick={onLogWalkIn} className="btn-gold">
              <Plus className="h-4 w-4" /> Log Walk-In Candidate
            </button>
          )}
          <div className="flex items-center gap-1 rounded-xl border border-line bg-white p-1 shadow-card">
            {([['board', LayoutGrid, 'Pipeline'], ['table', Table2, 'Table']]).map(([v, Icon, label]) => (
              <button
                key={v}
                onClick={() => setView(v)}
                className={`flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition-all ${
                  view === v ? 'bg-navy-900 text-white shadow-card' : 'text-slate-500 hover:text-navy-900'
                }`}
              >
                <Icon className="h-3.5 w-3.5" /> {label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-3 animate-fade-up md:flex-row md:items-center" style={{ animationDelay: '100ms' }}>
        <div className="relative flex-1 md:max-w-xs">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search name, phone or reference…"
            className="input-base pl-9"
            maxLength={100}
          />
        </div>
        <div className="flex gap-2 overflow-x-auto pb-1">
          {deptOptions.map((d) => (
            <button
              key={d}
              onClick={() => setDept(d)}
              className={`shrink-0 rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all ${
                dept === d ? 'bg-navy-900 text-white shadow-card' : 'border border-line bg-white text-slate-500 hover:text-navy-900'
              }`}
            >
              {d}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1.5 shrink-0 rounded-xl border border-line bg-white px-3 py-2 shadow-card">
          {[1, 2, 3, 4, 5].map((n) =>
            rating >= n ? (
              <Star key={n} onClick={() => setRating(0)} className="h-4 w-4 cursor-pointer fill-gold-500 text-gold-500" />
            ) : (
              <Star key={n} onClick={() => setRating(n)} className="h-4 w-4 cursor-pointer text-slate-300 transition-colors hover:text-gold-400" />
            ),
          )}
          {rating > 0 && <span className="ml-1 text-[11px] font-semibold text-navy-900">{rating}+</span>}
        </div>
        <button
          onClick={load}
          disabled={loading}
          className="btn-ghost shrink-0 justify-center text-xs disabled:opacity-60"
          title="Refresh"
        >
          {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />} Refresh
        </button>
      </div>

      {error && (
        <div className="card animate-fade-up flex flex-col items-center gap-3 p-8 text-center">
          <AlertCircle className="h-9 w-9 text-rose-400" />
          <p className="text-sm font-semibold text-navy-900">{error}</p>
          <button onClick={load} className="btn-gold">
            <RefreshCw className="h-4 w-4" /> Try again
          </button>
        </div>
      )}

      {!error && loading && cands.length === 0 && (
        <div className="card flex items-center justify-center gap-3 p-10 text-sm font-medium text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin text-gold-600" /> Loading candidates…
        </div>
      )}

      {isEmpty && (
        <div className="card animate-fade-up flex flex-col items-center gap-3 p-8 text-center sm:p-14">
          <UserPlus className="h-10 w-10 text-slate-300" />
          <p className="font-display text-lg font-semibold text-navy-900">No walk-ins logged yet</p>
          <p className="max-w-sm text-sm text-slate-500">
            Candidates appear here as soon as the first walk-in is logged.
          </p>
          {onLogWalkIn && (
            <button onClick={onLogWalkIn} className="btn-gold">
              <Plus className="h-4 w-4" /> Log Walk-In Candidate
            </button>
          )}
        </div>
      )}

      {!error && !isEmpty && !(loading && cands.length === 0) && (view === 'board' ? (
        <div className="grid animate-fade-up grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
          {STAGES.map(({ id, label }) => {
            const list = filtered.filter((c) => c.stage === id);
            return (
              <div key={id} className="flex flex-col rounded-2xl border border-line bg-canvas/70 p-3">
                <div className="mb-3 flex items-center justify-between px-1">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-600">{label}</span>
                  <span className="num rounded-full bg-white px-2 py-0.5 text-[11px] font-bold text-navy-900 ring-1 ring-line">
                    {list.length}
                  </span>
                </div>
                <div className="flex-1 space-y-2.5">
                  {list.map((c) => (
                    <div
                      key={c.id}
                      onClick={() => onOpenCandidate(c)}
                      className="w-full rounded-xl border border-line bg-white p-3.5 shadow-card transition-all duration-300 hover:-translate-y-0.5 hover:border-gold-500/50 hover:shadow-lift cursor-pointer"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-navy-900 text-[10px] font-bold text-gold-400">
                          {initials(c.name)}
                        </span>
                        <span className="num truncate text-[10px] font-semibold text-slate-400">{c.referenceNo}</span>
                      </div>
                      <p className="mt-2.5 truncate text-sm font-bold text-navy-900">{c.name}</p>
                      <p className="truncate text-[11px] text-slate-500">{c.position || 'Position not set'}</p>
                      <div className="mt-2 flex items-center justify-between">
                        <span className={`badge ${stageTone[c.stage]} !text-[10px]`}>{c.rating ? `${c.rating}★` : 'New'}</span>
                        <span className="num text-[10px] font-semibold text-slate-400">{c.date}</span>
                      </div>
                      {withWhom(c) && (
                        <p className="mt-2.5 truncate border-t border-line pt-2 text-[10px] font-semibold text-gold-700">
                          {withWhom(c)}
                        </p>
                      )}
                      {c.stage === 'walk-in' && (
                        <p className="mt-2.5 truncate border-t border-line pt-2 text-[10px] font-semibold text-slate-400">
                          Round 2 not allocated yet
                        </p>
                      )}
                    </div>
                  ))}
                  {list.length === 0 && <EmptyHint>No candidates</EmptyHint>}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="card animate-fade-up overflow-hidden" style={{ animationDelay: '140ms' }}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px]">
              <thead className="border-b border-line bg-canvas/80">
                <tr>
                  {['Candidate', 'Position', 'Department', 'Experience', 'Expected', 'Rating', 'Stage', ''].map((h) => (
                    <th key={h} className="th-cell">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line/70">
                {filtered.map((c) => (
                  <tr key={c.id} onClick={() => onOpenCandidate(c)} className="cursor-pointer transition-colors hover:bg-gold-500/[0.04]">
                    <td className="td-cell">
                      <div className="flex items-center gap-3">
                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-navy-900 text-[10px] font-bold text-gold-400">
                          {initials(c.name)}
                        </span>
                        <div>
                          <p className="text-sm font-bold text-navy-900">{c.name}</p>
                          <p className="num text-[11px] text-slate-500">{c.phone}</p>
                        </div>
                      </div>
                    </td>
                    <td className="td-cell text-xs">{c.position || '—'}</td>
                    <td className="td-cell text-xs">{c.dept || '—'}</td>
                    <td className="td-cell max-w-[16rem] truncate text-xs">{c.experience || '—'}</td>
                    <td className="td-cell num text-xs font-bold">{inr(c.expectedSalary)}</td>
                    <td className="td-cell">
                      <span className={`badge ${ratingTone(c.rating)}`}>{c.rating ? `${c.rating} / 5` : 'Pending'}</span>
                    </td>
                    <td className="td-cell">
                      <span className={`badge ${stageTone[c.stage]}`}>{stageLabel(c.stage)}</span>
                      {withWhom(c) && <p className="mt-1 text-[10px] font-semibold text-gold-700">{withWhom(c)}</p>}
                    </td>
                    <td className="td-cell">
                      <ChevronRight className="h-4 w-4 text-slate-300" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {filtered.length === 0 && <EmptyHint>No candidates match the current filters</EmptyHint>}
        </div>
      ))}

      {!error && total > cands.length && (
        <p className="text-[11px] text-slate-400">
          Showing the latest {cands.length} of {total} candidates. Use search or the department filter to narrow down.
        </p>
      )}

      {/* Mobile card list when in table view on small screens is handled by horizontal scroll; board is primary mobile view */}
      <p className="flex items-center gap-2 text-[11px] text-slate-400 md:hidden">
        <Columns3 className="h-3.5 w-3.5" /> Tip: the pipeline board is best on mobile.
      </p>
    </div>
    <Footer />
    </>
  );
}

function InterviewNotes({ candidate }) {
  const rounds = candidate.rounds || [];
  return (
    <div className="space-y-4">
      {candidate.stage === 'rejected' && candidate.rejectionReason && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-3">
          <p className="text-[10px] font-bold uppercase tracking-wider text-rose-700">Reason for rejection</p>
          <p className="mt-1 whitespace-pre-wrap break-words text-xs text-rose-900">{candidate.rejectionReason}</p>
        </div>
      )}
      {candidate.reasonForLeaving && (
        <div>
          <p className="text-[10px] font-bold uppercase tracking-wider text-gold-700">Round 1 · Reason for leaving previous company</p>
          <p className="mt-1 whitespace-pre-wrap break-words text-xs leading-relaxed text-navy-800">{candidate.reasonForLeaving}</p>
        </div>
      )}
      {rounds.length === 0 && <p className="text-xs text-slate-500">No interview rounds yet.</p>}
      {rounds.map((r) => {
        const sections = [
          ['Interview date', r.interview_date],
          ['Experience', r.experience],
          ['Review of the candidate', r.review],
          ['Overall feedback', r.overall_feedback],
          ['Remarks', r.remarks],
          ['Note', r.note],
        ].filter(([, value]) => value);
        const pending = r.status !== 'completed';
        return (
          <div key={r.id} className="space-y-2 border-t border-line pt-3 first:border-t-0 first:pt-0">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-bold text-navy-900">
                {r.round_number === 1 ? 'Earlier notes' : `Round ${r.round_number}`}
                {r.interviewer_name ? ` · ${r.interviewer_name}` : ''}
              </p>
              {r.decision && <span className="badge !text-[10px] bg-navy-900/5 text-navy-800">{DECISION_LABELS[r.decision] || r.decision}</span>}
              {!r.decision && pending && <span className="badge !text-[10px] bg-gold-500/15 text-gold-700">In progress</span>}
            </div>
            {r.rating !== null && r.rating !== undefined && (
              <p className="num text-[11px] font-bold text-navy-900">{r.rating} / 5 ★</p>
            )}
            {sections.length === 0 ? (
              <p className="text-xs text-slate-500">No notes yet.</p>
            ) : (
              sections.map(([heading, value]) => (
                <div key={heading}>
                  <p className="text-[10px] font-bold uppercase tracking-wider text-gold-700">{heading}</p>
                  <p className="mt-1 whitespace-pre-wrap break-words text-xs leading-relaxed text-navy-800">{value}</p>
                </div>
              ))
            )}
          </div>
        );
      })}
    </div>
  );
}

export function CandidateDrawer({
  candidate,
  onClose,
  onOpenEval,
  onChanged,
  onAddToDirectory,
}) {
  const [busy, setBusy] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState('');
  const [detail, setDetail] = useState(candidate);

  useEffect(() => {
    let cancelled = false;
    setDetail(candidate);
    recruitmentAPI.getCandidate(candidate.id)
      .then((full) => {
        if (!cancelled) setDetail(toCandidateView(full));
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [candidate.id, candidate.stage, candidate.currentRound]);

  const view = detail || candidate;

  const reject = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const updated = await recruitmentAPI.reject(candidate.id, reason.trim());
      onChanged?.(toCandidateView(updated));
      toast(`${candidate.name} rejected`);
      setRejecting(false);
      setReason('');
    } catch (err) {
      toast(err.message || 'Could not reject the candidate', 'error');
    } finally {
      setBusy(false);
    }
  };

  const canReject = !!view.access?.reject && view.stage !== 'final-review';

  return (
    <div className="fixed inset-0 z-[80] flex justify-end">
      <div className="absolute inset-0 animate-fade-in bg-navy-950/50 backdrop-blur-sm" onClick={onClose} />
      <div className="relative flex h-full w-full max-w-4xl animate-slide-in-right flex-col bg-canvas shadow-drawer md:my-4 md:mr-4 md:rounded-2xl md:border md:border-line">
        {/* Drawer header */}
        <div className="flex items-center gap-3 border-b border-line bg-navy-900 px-4 py-4 sm:gap-4 sm:px-5 md:rounded-t-2xl">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-gold-400 to-gold-600 text-sm font-bold text-navy-900">
            {initials(view.name)}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate font-display text-lg font-semibold text-white">{view.name}</p>
            <p className="truncate text-xs text-slate-400">
              {[view.position, view.dept].filter(Boolean).join(' · ') || 'Position and department not set'}
            </p>
          </div>
          <span className={`badge ${stageTone[view.stage]} hidden sm:inline-flex`}>
            {stageLabel(view.stage)}
          </span>
          <button onClick={onClose} className="rounded-xl p-2 text-slate-400 transition-colors hover:bg-white/10 hover:text-white">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="grid flex-1 grid-cols-1 overflow-y-auto md:grid-cols-2 md:overflow-hidden">
          {/* Left: interview notes (round 1) */}
          <div className="hidden flex-col border-r border-line bg-slate-100/70 md:flex md:overflow-hidden">
            <div className="flex items-center justify-between px-5 py-3">
              <div className="flex items-center gap-2 text-xs font-semibold text-navy-800">
                <FileText className="h-4 w-4 text-gold-600" /> Interview rounds
              </div>
              {view.hasResume ? (
                <button
                  type="button"
                  onClick={() => openResume(recruitmentAPI, view.id).catch((err) => toast(err.message || 'Could not open the resume', 'error'))}
                  className="truncate text-[11px] font-semibold text-blue-600 hover:underline"
                >
                  View resume · {view.resumeFile}
                </button>
              ) : (
                <span className="truncate text-[11px] text-slate-400">No resume uploaded</span>
              )}
            </div>
            <div className="flex-1 overflow-y-auto px-5 pb-6">
              <div className="rounded-xl bg-white p-5 shadow-card ring-1 ring-line">
                <InterviewNotes candidate={view} />
              </div>
            </div>
          </div>

          {/* Right: details */}
          <div className="flex flex-col gap-5 p-5 md:overflow-y-auto md:p-6">
            <div>
              <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Contact</p>
              <div className="mt-2 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                {[
                  { icon: Hash, label: 'Reference No.', value: view.referenceNo },
                  { icon: Phone, label: 'Phone', value: view.phone },
                  { icon: CalendarDays, label: 'Walk-in Date', value: view.date },
                  { icon: Wallet, label: 'Expected Salary', value: inr(view.expectedSalary) },
                  { icon: Wallet, label: 'Previous Salary', value: inr(view.previousSalary) },
                  { icon: FileText, label: 'Reference', value: view.referrer || '—' },
                  { icon: UserRound, label: 'Logged by', value: view.createdBy || '—' },
                ].map(({ icon: Icon, label, value }) => (
                  <div key={label} className="rounded-xl border border-line bg-white p-3 shadow-card">
                    <p className="flex items-center gap-1.5 text-[10px] font-semibold text-slate-400">
                      <Icon className="h-3 w-3" /> {label}
                    </p>
                    <p className="num mt-1 truncate text-xs font-bold text-navy-900">{value}</p>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Experience</p>
              <p className="mt-1.5 whitespace-pre-wrap break-words rounded-xl border border-line bg-white p-3 text-xs leading-relaxed text-navy-800 shadow-card">
                {view.experience || '—'}
              </p>
            </div>

            <div>
              <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Languages</p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {view.languages.length === 0 && <span className="text-xs text-slate-500">—</span>}
                {view.languages.map((l) => (
                  <span key={l} className="badge bg-navy-900/5 text-navy-800">{l}</span>
                ))}
              </div>
            </div>

            <div>
              <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Latest Interview Rating</p>
              <div className="mt-1.5 flex items-center gap-2">
                {[1, 2, 3, 4, 5].map((n) =>
                  view.rating && n <= view.rating ? (
                    <Star key={n} className="h-5 w-5 fill-gold-500 text-gold-500" />
                  ) : view.rating && n === Math.ceil(view.rating) && view.rating % 1 !== 0 ? (
                    <StarHalf key={n} className="h-5 w-5 fill-gold-500 text-gold-500" />
                  ) : (
                    <Star key={n} className="h-5 w-5 text-slate-300" />
                  ),
                )}
                <span className="num text-xs font-bold text-navy-900">{view.rating ? `${view.rating} / 5` : '—'}</span>
              </div>
            </div>

            {/* Interview notes on small screens (the left panel is desktop-only) */}
            <div className="md:hidden">
              <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Interview rounds</p>
              <div className="mt-1.5 rounded-xl border border-line bg-white p-4 shadow-card">
                <InterviewNotes candidate={view} />
              </div>
            </div>

            {view.stage === 'selected' && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3 text-xs font-semibold text-emerald-800">
                Selected{view.joiningDate ? ` · joins ${view.joiningDate}` : ''}
                {onAddToDirectory && (
                  <button
                    type="button"
                    className="btn-gold mt-2 w-full justify-center"
                    onClick={() => onAddToDirectory(view)}
                  >
                    Add to Employee Directory
                  </button>
                )}
              </div>
            )}

            {(withWhom(view) || view.stage === 'walk-in' || view.stage === 'final-review') && (
              <div className="rounded-xl border border-gold-500/30 bg-gold-500/[0.06] p-3 text-xs font-semibold text-gold-800">
                {withWhom(view)
                  || (view.stage === 'walk-in' ? 'Round 2 not allocated yet' : 'Waiting for the final HR discussion')}
              </div>
            )}

            {canReject && (
              <div>
                <div className="flex flex-wrap gap-2">
                  {!rejecting && (
                    <button
                      disabled={busy}
                      onClick={() => setRejecting(true)}
                      className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 transition-all hover:bg-rose-100 disabled:opacity-50"
                    >
                      Reject candidate…
                    </button>
                  )}
                </div>
                {rejecting && (
                  <div className="mt-3 rounded-xl border border-rose-200 bg-rose-50/60 p-3">
                    <label className="text-[11px] font-semibold text-rose-800" htmlFor="reject-reason">
                      Reason for rejection (required)
                    </label>
                    <textarea
                      id="reject-reason"
                      rows={3}
                      maxLength={2000}
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                      className="input-base mt-1.5 resize-none bg-white"
                      placeholder="Why is this candidate not moving forward?"
                    />
                    <div className="mt-2 flex justify-end gap-2">
                      <button
                        onClick={() => {
                          setRejecting(false);
                          setReason('');
                        }}
                        className="btn-ghost text-xs"
                      >
                        Cancel
                      </button>
                      <button
                        disabled={busy || reason.trim().length < 3}
                        onClick={reject}
                        className="rounded-lg bg-rose-600 px-3 py-2 text-xs font-semibold text-white transition-all hover:bg-rose-700 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {busy ? 'Rejecting…' : 'Confirm rejection'}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            <div className="mt-auto space-y-2.5 border-t border-line pt-5">
              <button onClick={() => onOpenEval(view)} className="btn-gold w-full justify-center">
                <FileText className="h-4 w-4" /> Open Digital Evaluation Sheet
              </button>
              <button onClick={onClose} className="btn-ghost w-full justify-center">Close</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
