import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle, CalendarDays, ChevronRight, ClipboardCheck, FileText, Loader2, RefreshCw, UserRound, Wallet,
} from 'lucide-react';
import { Footer } from '../components/Footer';
import { inr, stageTone } from '../data/types';
import { recruitmentAPI } from '../services/api';
import { formatDate, initials, toCandidateView } from '../utils/candidateView';

const PAGE_SIZE = 200;

/** What this person has to do for a candidate, in plain words */
function task(c) {
  if (c.stage === 'final-review') return { label: 'Final HR discussion', tone: stageTone['final-review'] };
  return { label: `Round ${c.currentRound} interview`, tone: stageTone.interviewing };
}

/** When the round was handed over (falls back to the walk-in date) */
function allocatedOn(c) {
  const current = c.rounds.find((r) => r.round_number === c.currentRound);
  return current?.assigned_at ? formatDate(current.assigned_at) : c.date;
}

function allocatedBy(c) {
  const current = c.rounds.find((r) => r.round_number === c.currentRound);
  return current?.assigned_by_name || '';
}

/**
 * Interview Evaluation module landing page.
 * Shows only the candidates that are waiting for the signed-in person (an interview round
 * allocated to them, or the final HR discussion). It needs no access to Recruitment & Walk-Ins.
 */
export function MyInterviews({ onOpenSheet, refreshToken }) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const latestRequest = useRef(0);

  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setLoading(true);
    setError('');
    try {
      const res = await recruitmentAPI.listCandidates({ mine: true, limit: PAGE_SIZE });
      if (requestId !== latestRequest.current) return;
      setItems((res.items || []).map(toCandidateView));
    } catch (err) {
      if (requestId !== latestRequest.current) return;
      setError(err.message || 'Could not load your interviews');
    } finally {
      if (requestId === latestRequest.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshToken]);

  const firstLoad = loading && items.length === 0 && !error;

  return (
    <>
      <div className="page-shell">
        <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
          <div className="animate-fade-up min-w-0">
            <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">Interview Evaluation</p>
            <h1 className="mt-1 font-display text-xl font-semibold text-navy-900 sm:text-2xl md:text-3xl">My Interviews</h1>
            <p className="mt-1 text-sm text-slate-500">
              Candidates that have been handed to you. Open one to continue the same evaluation sheet.
            </p>
          </div>
          <button
            onClick={load}
            disabled={loading}
            className="btn-ghost w-fit shrink-0 justify-center text-xs disabled:opacity-60"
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

        {firstLoad && (
          <div className="card flex items-center justify-center gap-3 p-10 text-sm font-medium text-slate-500">
            <Loader2 className="h-5 w-5 animate-spin text-gold-600" /> Loading your interviews…
          </div>
        )}

        {!error && !loading && items.length === 0 && (
          <div className="card animate-fade-up flex flex-col items-center gap-3 p-8 text-center sm:p-14">
            <ClipboardCheck className="h-10 w-10 text-slate-300" />
            <p className="font-display text-lg font-semibold text-navy-900">Nothing is waiting for you</p>
            <p className="max-w-sm text-sm text-slate-500">
              When HR or another interviewer hands a candidate to you, it will appear here.
            </p>
          </div>
        )}

        {!error && items.length > 0 && (
          <div className="grid animate-fade-up grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {items.map((c) => {
              const t = task(c);
              const by = allocatedBy(c);
              return (
                <button
                  key={c.id}
                  onClick={() => onOpenSheet(c)}
                  className="group flex flex-col rounded-2xl border border-line bg-white p-4 text-left shadow-card transition-all duration-300 hover:-translate-y-0.5 hover:border-gold-500/50 hover:shadow-lift sm:p-5"
                >
                  <div className="flex items-start gap-3">
                    <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-navy-900 text-xs font-bold text-gold-400">
                      {initials(c.name)}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-bold text-navy-900">{c.name}</p>
                      <p className="truncate text-[11px] text-slate-500">
                        {[c.position, c.dept].filter(Boolean).join(' · ') || 'Position not set'}
                      </p>
                    </div>
                    <ChevronRight className="mt-1 h-4 w-4 shrink-0 text-slate-300 transition-transform group-hover:translate-x-0.5" />
                  </div>

                  <div className="mt-3">
                    <span className={`badge ${t.tone}`}>{t.label}</span>
                  </div>

                  <dl className="mt-3 grid grid-cols-2 gap-2 border-t border-line pt-3 text-[11px]">
                    <div className="min-w-0">
                      <dt className="flex items-center gap-1 text-slate-400"><FileText className="h-3 w-3" /> Reference</dt>
                      <dd className="num mt-0.5 truncate font-semibold text-navy-900">{c.referenceNo}</dd>
                    </div>
                    <div className="min-w-0">
                      <dt className="flex items-center gap-1 text-slate-400"><CalendarDays className="h-3 w-3" /> Handed over</dt>
                      <dd className="mt-0.5 truncate font-semibold text-navy-900">{allocatedOn(c)}</dd>
                    </div>
                    <div className="min-w-0">
                      <dt className="flex items-center gap-1 text-slate-400"><UserRound className="h-3 w-3" /> From</dt>
                      <dd className="mt-0.5 truncate font-semibold text-navy-900">{by || c.createdBy || '—'}</dd>
                    </div>
                    <div className="min-w-0">
                      <dt className="flex items-center gap-1 text-slate-400"><Wallet className="h-3 w-3" /> Expects</dt>
                      <dd className="num mt-0.5 truncate font-semibold text-navy-900">{inr(c.expectedSalary)}</dd>
                    </div>
                  </dl>
                </button>
              );
            })}
          </div>
        )}
      </div>
      <Footer />
    </>
  );
}
