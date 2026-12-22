import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Loader2, AlertCircle, RefreshCw, ArrowLeft, ArrowRight, Lock, CheckCircle2, Check, ShieldCheck, X, Trash2,
  ClipboardList, KeyRound,
} from 'lucide-react';
import { exitAPI } from '../../services/api';
import { formatDay } from '../../utils/employeeView';
import { ExitPdfView, FontNotice, useExitPdf } from './ExitPdf';

/* ------------------------------------------------------------------ small pieces */

const Label = ({ children, required }) => (
  <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
    {children}{required && <span className="text-rose-500"> *</span>}
  </span>
);

function Text({ label, value, onChange, max, rows = 4, disabled = false, hint }) {
  return (
    <label className="block">
      <Label>{label}</Label>
      <textarea
        className="input-base mt-1.5 min-h-[7rem] resize-y !text-base leading-relaxed"
        rows={rows}
        maxLength={max}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
      />
      <span className="mt-1 flex justify-between gap-3 text-[11px] text-slate-400">
        <span>{hint}</span>
        <span className="num shrink-0">{value.length}/{max}</span>
      </span>
    </label>
  );
}

/** "Voluntary: Career Growth" for a { group, key, other_text } reason ("—" when none is chosen) */
function reasonText(definition, reason) {
  const group = definition.reason_groups.find((g) => g.key === reason?.group);
  const item = group?.reasons.find((x) => x.key === reason?.key);
  if (!item) return '—';
  return `${group.label}: ${item.label}${reason.other_text ? ` (${reason.other_text})` : ''}`;
}

/** The reasons for separation, as large tap targets. `value` is { group, key, other_text }. */
export function ReasonPicker({ definition, value, onChange, otherMax }) {
  const pick = (group, key) =>
    onChange({ group, key, other_text: key === definition.other_reason ? value?.other_text || '' : '' });
  return (
    <div className="space-y-4">
      {definition.reason_groups.map((group) => (
        <fieldset key={group.key}>
          <legend className="text-xs font-bold text-navy-900">{group.label}</legend>
          <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {group.reasons.map((reason) => {
              const on = value?.group === group.key && value?.key === reason.key;
              return (
                <button
                  key={reason.key}
                  type="button"
                  role="radio"
                  aria-checked={on}
                  onClick={() => pick(group.key, reason.key)}
                  className={`flex min-h-[3rem] items-center gap-3 rounded-xl border px-3.5 py-2.5 text-left text-sm font-semibold transition-all ${
                    on
                      ? 'border-navy-900 bg-navy-900 text-white shadow-card'
                      : 'border-line bg-white text-navy-900 hover:border-gold-500/60'
                  }`}
                >
                  <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border ${on ? 'border-gold-400 bg-gold-400 text-navy-900' : 'border-slate-300'}`}>
                    {on && <Check className="h-3.5 w-3.5" />}
                  </span>
                  {reason.label}
                </button>
              );
            })}
          </div>
          {value?.group === group.key && value?.key === definition.other_reason && (
            <input
              className="input-base mt-2 !text-base"
              maxLength={otherMax}
              value={value.other_text || ''}
              onChange={(e) => onChange({ ...value, other_text: e.target.value })}
              placeholder="Write the reason"
              aria-label="Write the other reason"
              autoComplete="off"
            />
          )}
        </fieldset>
      ))}
    </div>
  );
}

function Shell({ title, subtitle, steps, step, headerRight, children, footer }) {
  return (
    <div className="fixed inset-0 z-[70] flex flex-col bg-canvas" role="dialog" aria-modal="true" aria-label="Exit interview">
      <header className="shrink-0 bg-navy-900 px-4 py-3.5 sm:px-8">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-3">
          <div className="min-w-0">
            <h1 className="truncate font-display text-base font-semibold text-white sm:text-xl">{title}</h1>
            {subtitle && <p className="truncate text-[11px] text-slate-300 sm:text-xs">{subtitle}</p>}
          </div>
          {headerRight}
        </div>
        {steps && (
          <div className="mx-auto mt-3 flex max-w-3xl gap-1.5" aria-label={`Step ${step + 1} of ${steps}`}>
            {Array.from({ length: steps }, (_, i) => (
              <span key={i} className={`h-1.5 flex-1 rounded-full ${i <= step ? 'bg-gold-400' : 'bg-white/15'}`} />
            ))}
          </div>
        )}
      </header>
      <main className="min-h-0 flex-1 overflow-y-auto px-4 py-6 sm:px-8 sm:py-8">
        <div className="mx-auto max-w-3xl">{children}</div>
      </main>
      {footer && (
        <footer className="shrink-0 border-t border-line bg-white px-4 py-3 sm:px-8">
          <div className="mx-auto max-w-3xl">{footer}</div>
        </footer>
      )}
    </div>
  );
}

function Failure({ message, onRetry, onClose }) {
  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center bg-canvas p-6">
      <div className="card max-w-md space-y-3 p-8 text-center">
        <AlertCircle className="mx-auto h-8 w-8 text-rose-500" />
        <p className="text-sm font-semibold text-navy-900">{message}</p>
        <div className="flex justify-center gap-2">
          <button type="button" onClick={onRetry} className="btn-ghost inline-flex items-center gap-1.5">
            <RefreshCw className="h-3.5 w-3.5" /> Try again
          </button>
          <button type="button" onClick={onClose} className="btn-gold">Close</button>
        </div>
      </div>
    </div>
  );
}

/** HR's password, asked on the hand-back screen and before leaving. */
function PasswordBox({ onSubmit, busy, error, label = 'HR password', action = 'Continue' }) {
  const [password, setPassword] = useState('');
  const input = useRef(null);
  useEffect(() => { input.current?.focus(); }, []);
  const submit = (e) => {
    e.preventDefault();
    if (!password || busy) return;
    const typed = password;
    setPassword('');
    onSubmit(typed);
  };
  return (
    <form onSubmit={submit} className="space-y-2" noValidate>
      <label className="block">
        <Label>{label}</Label>
        <input
          ref={input}
          type="password"
          className="input-base mt-1.5 !text-base"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="off"
          maxLength={128}
        />
      </label>
      {error && <p role="alert" className="text-xs font-semibold text-rose-600">{error}</p>}
      <button type="submit" className="btn-gold inline-flex w-full items-center justify-center gap-2" disabled={busy || !password}>
        {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />} {action}
      </button>
    </form>
  );
}

/* ------------------------------------------------------------------ the kiosk */

const STEPS = 3;
const isBlank = (employee) =>
  !employee.reason?.key
  && !employee.employee_comments
  && employee.rating == null
  && Object.values(employee.answers || {}).every((v) => !v)
  && Object.values(employee.issues || {}).every((v) => v == null);

/**
 * The exit interview in "hand the tablet over" mode: no menus, just the form.
 *   intro -> 3 steps -> hand back to HR -> (HR's password) -> HR's part -> the PDF
 * Answers save as the person goes. After they tap "Hand back" the form is locked and the server stops
 * sending the answers until HR types their own password.
 */
export function ExitInterviewKiosk({ interviewId, onClose }) {
  const [phase, setPhase] = useState('loading'); // loading | error | intro | form | handback | hr | pdf
  const [loadError, setLoadError] = useState('');
  const [definition, setDefinition] = useState(null);
  const [interview, setInterview] = useState(null);
  const [employee, setEmployee] = useState(null);
  const [hr, setHr] = useState(null);
  const [step, setStep] = useState(0);
  const [stepError, setStepError] = useState('');
  const [saveState, setSaveState] = useState('idle'); // idle | saving | saved | error
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [passwordError, setPasswordError] = useState('');
  const [leaving, setLeaving] = useState(false);
  const [leaveError, setLeaveError] = useState('');

  const latest = useRef(null);
  const dirty = useRef(false);
  const timer = useRef(null);
  const queue = useRef(Promise.resolve());
  latest.current = employee;

  /* ---------- loading */
  const applyInterview = useCallback((data, form) => {
    setInterview(data);
    setEmployee(data.employee || null);
    setHr(data.hr || null);
    if (data.status === 'final') setPhase('pdf');
    else if (data.status === 'employee_done') setPhase(data.locked ? 'handback' : 'hr');
    else setPhase(data.employee && isBlank(data.employee) ? 'intro' : 'form');
    return form;
  }, []);

  const load = useCallback(() => {
    let cancelled = false;
    setPhase('loading');
    Promise.all([exitAPI.form(), exitAPI.get(interviewId)])
      .then(([form, data]) => {
        if (cancelled) return;
        setDefinition(form);
        applyInterview(data, form);
      })
      .catch((err) => {
        if (cancelled) return;
        setLoadError(err.message || 'Could not open the exit interview');
        setPhase('error');
      });
    return () => { cancelled = true; };
  }, [interviewId, applyInterview]);

  useEffect(() => load(), [load]);

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = previous; };
  }, []);
  useEffect(() => () => clearTimeout(timer.current), []);

  /* ---------- saving as they go */
  const persist = useCallback(() => {
    const run = queue.current.catch(() => {}).then(async () => {
      if (!dirty.current) return;
      const snapshot = latest.current;
      dirty.current = false;
      setSaveState('saving');
      try {
        await exitAPI.saveAnswers(interviewId, snapshot);
        setSaveState('saved');
      } catch (err) {
        dirty.current = true;
        setSaveState('error');
        throw err;
      }
    });
    queue.current = run;
    return run;
  }, [interviewId]);

  const edit = useCallback((changes) => {
    setEmployee((prev) => ({ ...prev, ...changes }));
    setStepError('');
    dirty.current = true;
    clearTimeout(timer.current);
    timer.current = setTimeout(() => { persist().catch(() => {}); }, 1200);
  }, [persist]);

  /* ---------- steps */
  const validate = (index) => {
    if (index === 0) {
      if (!employee.reason?.key) return 'Please choose your reason for leaving';
      if (employee.reason.key === definition.other_reason && !employee.reason.other_text?.trim()) return 'Please write the reason next to Other';
    }
    if (index === 2) {
      if (employee.rating == null) return 'Please choose your overall job satisfaction rating';
      if (employee.issues?.[definition.other_reason] && !employee.issues_other_text?.trim()) return 'Please write what the Other issue is';
    }
    return '';
  };

  const next = async () => {
    const problem = validate(step);
    if (problem) return setStepError(problem);
    setBusy(true);
    try {
      clearTimeout(timer.current);
      dirty.current = true;
      await persist();
      setStep((s) => Math.min(s + 1, STEPS - 1));
      document.querySelector('main')?.scrollTo({ top: 0 });
    } catch (err) {
      setStepError(err.message || 'Could not save your answers');
    } finally {
      setBusy(false);
    }
  };

  const back = () => {
    setStepError('');
    setStep((s) => Math.max(s - 1, 0));
    document.querySelector('main')?.scrollTo({ top: 0 });
  };

  const handBack = async () => {
    const problem = validate(0) || validate(2);
    if (problem) {
      setConfirming(false);
      return setStepError(problem);
    }
    setBusy(true);
    try {
      clearTimeout(timer.current);
      dirty.current = false;
      const data = await exitAPI.submit(interviewId, latest.current);
      setConfirming(false);
      setInterview(data);
      setEmployee(null);
      setHr(null);
      setPhase('handback');
    } catch (err) {
      setConfirming(false);
      setStepError(err.message || 'Could not hand the form back');
    } finally {
      setBusy(false);
    }
  };

  /* ---------- HR */
  const unlock = async (password) => {
    setBusy(true);
    setPasswordError('');
    try {
      const data = await exitAPI.unlock(interviewId, password);
      applyInterview(data, definition);
    } catch (err) {
      setPasswordError(err.message || 'Could not open HR\'s part');
    } finally {
      setBusy(false);
    }
  };

  const finalise = async () => {
    setBusy(true);
    setStepError('');
    try {
      const data = await exitAPI.finalise(interviewId, hr);
      setInterview(data);
      setPhase('pdf');
    } catch (err) {
      setStepError(err.message || 'Could not finalise the form');
    } finally {
      setBusy(false);
    }
  };

  const saveHrAndClose = async () => {
    setBusy(true);
    setStepError('');
    try {
      await exitAPI.saveHr(interviewId, hr);
      onClose();
    } catch (err) {
      setStepError(err.message || 'Could not save');
    } finally {
      setBusy(false);
    }
  };

  /* ---------- leaving early (HR only) */
  const leave = async (password, discard) => {
    setBusy(true);
    setLeaveError('');
    try {
      if (discard) await exitAPI.cancel(interviewId, password);
      else {
        clearTimeout(timer.current);
        if (dirty.current) await persist().catch(() => {});
        await exitAPI.unlock(interviewId, password);
      }
      onClose();
    } catch (err) {
      setLeaveError(err.message || 'Could not leave this screen');
    } finally {
      setBusy(false);
    }
  };

  const pdfState = useExitPdf(phase === 'pdf' ? interviewId : null);

  const title = definition?.title || 'Exit Interview';
  const who = interview?.employee_name || '';
  const header = interview?.header || {};

  const leaveButton = (
    <button
      type="button"
      onClick={() => { setLeaving(true); setLeaveError(''); }}
      className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-white/15 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 transition hover:bg-white/10"
    >
      <Lock className="h-3.5 w-3.5" /> HR only
    </button>
  );

  /* ------------------------------------------------------------------ render */

  if (phase === 'loading') {
    return (
      <div className="fixed inset-0 z-[70] flex items-center justify-center bg-canvas">
        <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" /> Opening the form…</p>
      </div>
    );
  }
  if (phase === 'error') return <Failure message={loadError} onRetry={load} onClose={onClose} />;

  const leaveDialog = leaving && (
    <LeaveDialog
      draft={interview?.status === 'draft'}
      busy={busy}
      error={leaveError}
      onSubmit={leave}
      onCancel={() => setLeaving(false)}
    />
  );

  /* ---------- intro */
  if (phase === 'intro') {
    return (
      <>
        <Shell title={title} subtitle={who} headerRight={leaveButton}>
          <div className="card space-y-5 p-6 sm:p-8">
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gold-500/15 text-gold-600"><ClipboardList className="h-6 w-6" /></span>
            <div>
              <h2 className="font-display text-xl font-semibold text-navy-900 sm:text-2xl">Hello {who.split(' ')[0] || 'there'}</h2>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">
                Thank you for your time with us. This short form asks why you are leaving and how your time here
                was. Please answer honestly: your answers go to HR and help the company improve.
              </p>
            </div>
            <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
              {[
                ['Employee ID', header.employee_id],
                ['Job title', header.job_title],
                ['Department', header.department],
                ['Last working day', header.last_working_day ? formatDay(header.last_working_day) : ''],
              ].filter(([, v]) => v).map(([k, v]) => (
                <div key={k} className="rounded-xl border border-line bg-canvas/60 px-3.5 py-2.5">
                  <dt className="text-[10px] font-bold uppercase tracking-wider text-slate-400">{k}</dt>
                  <dd className="mt-0.5 font-semibold text-navy-900">{v}</dd>
                </div>
              ))}
            </dl>
            <p className="text-xs text-slate-500">It takes about five minutes. Your answers are saved as you go. You will sign a printed copy at the end.</p>
            <button type="button" className="btn-gold inline-flex w-full items-center justify-center gap-2 !py-3.5 !text-base sm:w-auto" onClick={() => setPhase('form')}>
              Start <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </Shell>
        {leaveDialog}
      </>
    );
  }

  /* ---------- the form, step by step */
  if (phase === 'form' && employee && definition) {
    const limits = definition.limits;
    const stepTitles = ['Why are you leaving?', 'Your experience', 'Job satisfaction'];
    return (
      <>
        <Shell
          title={title}
          subtitle={`${who} · Step ${step + 1} of ${STEPS}`}
          steps={STEPS}
          step={step}
          headerRight={leaveButton}
          footer={(
            <div className="space-y-2">
              {(stepError || saveState === 'error') && (
                <p role="alert" className="text-xs font-semibold text-rose-600">
                  {stepError || 'Your last change could not be saved. Check your connection; it will retry when you continue.'}
                </p>
              )}
              {confirming ? (
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <p className="text-sm font-semibold text-navy-900">Hand the form back to HR? You will not be able to change your answers after this.</p>
                  <div className="flex gap-2">
                    <button type="button" className="btn-ghost" onClick={() => setConfirming(false)} disabled={busy}>Not yet</button>
                    <button type="button" className="btn-gold inline-flex items-center gap-2" onClick={handBack} disabled={busy}>
                      {busy && <Loader2 className="h-4 w-4 animate-spin" />} Yes, hand back
                    </button>
                  </div>
                </div>
              ) : (
                <div className="flex items-center justify-between gap-3">
                  <button type="button" className="btn-ghost inline-flex items-center gap-1.5 !py-3" onClick={back} disabled={step === 0 || busy}>
                    <ArrowLeft className="h-4 w-4" /> Back
                  </button>
                  <span className="hidden text-[11px] text-slate-400 sm:block">
                    {saveState === 'saving' ? 'Saving…' : saveState === 'saved' ? 'All answers saved' : ''}
                  </span>
                  {step < STEPS - 1 ? (
                    <button type="button" className="btn-gold inline-flex items-center gap-2 !py-3" onClick={next} disabled={busy}>
                      {busy && <Loader2 className="h-4 w-4 animate-spin" />} Next <ArrowRight className="h-4 w-4" />
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="btn-gold inline-flex items-center gap-2 !py-3"
                      disabled={busy}
                      onClick={async () => {
                        const problem = validate(2);
                        if (problem) return setStepError(problem);
                        setBusy(true);
                        try { dirty.current = true; clearTimeout(timer.current); await persist(); setConfirming(true); }
                        catch (err) { setStepError(err.message || 'Could not save your answers'); }
                        finally { setBusy(false); }
                      }}
                    >
                      {busy && <Loader2 className="h-4 w-4 animate-spin" />} I am done
                    </button>
                  )}
                </div>
              )}
            </div>
          )}
        >
          <div className="card space-y-6 p-5 sm:p-8">
            <h2 className="font-display text-lg font-semibold text-navy-900 sm:text-xl">{stepTitles[step]}</h2>

            {step === 0 && (
              <>
                <div className="space-y-2">
                  <Label required>Reason for separation</Label>
                  <ReasonPicker
                    definition={definition}
                    value={employee.reason}
                    otherMax={limits.other}
                    onChange={(reason) => edit({ reason })}
                  />
                </div>
                <Text
                  label="Anything you would like to add"
                  value={employee.employee_comments}
                  max={limits.comments}
                  rows={5}
                  onChange={(v) => edit({ employee_comments: v })}
                  hint="Optional"
                />
              </>
            )}

            {step === 1 && definition.questions.map((q, i) => (
              <Text
                key={q.key}
                label={`${i + 1}. ${q.label}`}
                value={employee.answers[q.key] || ''}
                max={limits.answer}
                rows={3}
                onChange={(v) => edit({ answers: { ...employee.answers, [q.key]: v } })}
              />
            ))}

            {step === 2 && (
              <>
                <div className="space-y-2">
                  <Label required>Overall job satisfaction rating</Label>
                  <div className="grid grid-cols-5 gap-2" role="radiogroup" aria-label="Overall job satisfaction rating">
                    {Array.from({ length: definition.rating.max - definition.rating.min + 1 }, (_, i) => definition.rating.min + i).map((n) => {
                      const on = employee.rating === n;
                      return (
                        <button
                          key={n}
                          type="button"
                          role="radio"
                          aria-checked={on}
                          onClick={() => edit({ rating: n })}
                          className={`num flex h-14 items-center justify-center rounded-xl border text-xl font-bold transition-all ${
                            on ? 'border-navy-900 bg-navy-900 text-gold-400 shadow-card' : 'border-line bg-white text-navy-900 hover:border-gold-500/60'
                          }`}
                        >
                          {n}
                        </button>
                      );
                    })}
                  </div>
                  <p className="flex justify-between text-[11px] text-slate-400"><span>{definition.rating.min} = lowest</span><span>{definition.rating.max} = highest</span></p>
                </div>

                <div className="space-y-2">
                  <Label>Impact of issues on your job satisfaction</Label>
                  <p className="text-xs text-slate-500">Mark an issue only if it affected you, and say whether the effect was negative or positive.</p>
                  <div className="divide-y divide-line overflow-hidden rounded-xl border border-line">
                    <div className="grid grid-cols-[1fr_5rem_5rem] items-center gap-2 bg-canvas px-3 py-2 text-[10px] font-bold uppercase tracking-wider text-slate-400 sm:grid-cols-[1fr_7rem_7rem]">
                      <span>Issue</span><span className="text-center">Negative</span><span className="text-center">Positive</span>
                    </div>
                    {definition.issues.map((issue) => {
                      const value = employee.issues[issue.key];
                      const set = (impact) => edit({ issues: { ...employee.issues, [issue.key]: value === impact ? null : impact } });
                      return (
                        <div key={issue.key} className="bg-white px-3 py-2">
                          <div className="grid grid-cols-[1fr_5rem_5rem] items-center gap-2 sm:grid-cols-[1fr_7rem_7rem]">
                            <span className="text-sm font-semibold text-navy-900">{issue.label}</span>
                            {definition.impacts.map((impact) => {
                              const on = value === impact;
                              const negative = impact === 'negative';
                              return (
                                <button
                                  key={impact}
                                  type="button"
                                  role="radio"
                                  aria-checked={on}
                                  aria-label={`${issue.label}: ${impact}`}
                                  onClick={() => set(impact)}
                                  className={`mx-auto flex h-10 w-12 items-center justify-center rounded-lg border transition-all ${
                                    on
                                      ? negative ? 'border-rose-500 bg-rose-500 text-white' : 'border-emerald-500 bg-emerald-500 text-white'
                                      : 'border-line bg-white text-transparent hover:border-gold-500/60'
                                  }`}
                                >
                                  <Check className="h-4 w-4" />
                                </button>
                              );
                            })}
                          </div>
                          {issue.other && value && (
                            <input
                              className="input-base mt-2 !text-base"
                              maxLength={limits.other}
                              value={employee.issues_other_text || ''}
                              onChange={(e) => edit({ issues_other_text: e.target.value })}
                              placeholder="What is this issue?"
                              aria-label="What is the other issue"
                              autoComplete="off"
                            />
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              </>
            )}
          </div>
        </Shell>
        {leaveDialog}
      </>
    );
  }

  /* ---------- handed back: only HR can go on */
  if (phase === 'handback') {
    return (
      <>
        <Shell title={title} subtitle={who} headerRight={leaveButton}>
          <div className="card mx-auto max-w-lg space-y-5 p-6 text-center sm:p-8">
            <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-50 text-emerald-600"><CheckCircle2 className="h-7 w-7" /></span>
            <div>
              <h2 className="font-display text-xl font-semibold text-navy-900">Thank you, {who.split(' ')[0]}</h2>
              <p className="mt-2 text-sm text-slate-600">Your answers are saved. Please hand this device back to HR.</p>
            </div>
            <div className="border-t border-line pt-5 text-left">
              <p className="mb-3 flex items-center gap-2 text-xs font-bold text-navy-900"><ShieldCheck className="h-4 w-4 text-gold-600" /> HR only: type your password to continue</p>
              <PasswordBox onSubmit={unlock} busy={busy} error={passwordError} action="Open HR's part" />
            </div>
          </div>
        </Shell>
        {leaveDialog}
      </>
    );
  }

  /* ---------- HR's part */
  if (phase === 'hr' && employee && hr && definition) {
    const limits = definition.limits;
    const effective = hr.reason?.key ? hr.reason : employee.reason;
    return (
      <Shell
        title={title}
        subtitle={`${who} · HR`}
        headerRight={(
          <button type="button" onClick={saveHrAndClose} disabled={busy} className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-white/15 px-2.5 py-1.5 text-[11px] font-semibold text-slate-200 transition hover:bg-white/10">
            <X className="h-3.5 w-3.5" /> Save &amp; close
          </button>
        )}
        footer={(
          <div className="space-y-2">
            {stepError && <p role="alert" className="text-xs font-semibold text-rose-600">{stepError}</p>}
            <div className="flex justify-end">
              <button type="button" className="btn-gold inline-flex items-center gap-2 !py-3" onClick={finalise} disabled={busy}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />} Finalise &amp; get the PDF
              </button>
            </div>
          </div>
        )}
      >
        <div className="space-y-5">
          <EmployeeSummary definition={definition} employee={employee} />

          <div className="card space-y-5 p-5 sm:p-8">
            <h2 className="font-display text-lg font-semibold text-navy-900">HR</h2>
            <div className="space-y-2">
              <Label>Reason for separation</Label>
              <p className="text-xs text-slate-500">
                The employee chose “{reasonText(definition, employee.reason)}”. Change it only if HR&apos;s records say otherwise.
              </p>
              <ReasonPicker definition={definition} value={effective} otherMax={limits.other} onChange={(reason) => setHr({ ...hr, reason })} />
              {hr.reason?.key && (
                <button type="button" className="btn-ghost !px-3 !py-1.5 text-xs" onClick={() => setHr({ ...hr, reason: { group: null, key: null, other_text: '' } })}>
                  Use the employee&apos;s choice
                </button>
              )}
            </div>
            <Text label="HR comments" value={hr.hr_comments} max={limits.comments} rows={4} onChange={(v) => { setStepError(''); setHr({ ...hr, hr_comments: v }); }} hint="Optional" />
            <div className="space-y-2">
              <Label required>Eligible for rehire</Label>
              <div className="grid max-w-xs grid-cols-2 gap-2" role="radiogroup" aria-label="Eligible for rehire">
                {['yes', 'no'].map((v) => {
                  const on = hr.eligible_for_rehire === v;
                  return (
                    <button
                      key={v}
                      type="button"
                      role="radio"
                      aria-checked={on}
                      onClick={() => { setStepError(''); setHr({ ...hr, eligible_for_rehire: v }); }}
                      className={`h-12 rounded-xl border text-sm font-bold capitalize transition-all ${on ? 'border-navy-900 bg-navy-900 text-gold-400' : 'border-line bg-white text-navy-900 hover:border-gold-500/60'}`}
                    >
                      {v}
                    </button>
                  );
                })}
              </div>
            </div>
            <p className="text-xs text-slate-500">Finalising locks the form so it can be printed and signed. Only someone with the right permission can reopen it.</p>
          </div>
        </div>
      </Shell>
    );
  }

  /* ---------- the PDF, ready to print */
  if (phase === 'pdf') {
    return (
      <Shell
        title={title}
        subtitle={`${who} · Ready to print`}
        footer={(
          <div className="flex justify-end">
            <button type="button" className="btn-gold inline-flex items-center gap-2 !py-3" onClick={onClose}>Done</button>
          </div>
        )}
      >
        <div className="space-y-3">
          <div className="flex gap-2.5 rounded-xl border border-emerald-300/60 bg-emerald-50 px-3.5 py-3 text-xs text-emerald-900">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <p>The exit interview is final and saved on {who}&apos;s profile. Print it, have it signed, and you can print it again from the profile any time.</p>
          </div>
          {interview?.exact_font === false && <FontNotice />}
          <ExitPdfView pdf={pdfState.pdf} state={pdfState.state} error={pdfState.error} onReload={pdfState.reload} tall />
        </div>
      </Shell>
    );
  }

  return null;
}

/** What the employee answered, read-only, for HR. */
function EmployeeSummary({ definition, employee }) {
  const reasonOf = (r) => reasonText(definition, r);
  return (
    <details className="card p-5 sm:p-6" open>
      <summary className="cursor-pointer text-sm font-bold text-navy-900">What the employee wrote</summary>
      <dl className="mt-4 space-y-4 text-sm">
        <div><dt className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Reason for separation</dt><dd className="mt-0.5 font-semibold text-navy-900">{reasonOf(employee.reason)}</dd></div>
        {employee.employee_comments && (
          <div><dt className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Comments</dt><dd className="mt-0.5 whitespace-pre-wrap text-slate-700">{employee.employee_comments}</dd></div>
        )}
        {definition.questions.map((q, i) => (
          <div key={q.key}>
            <dt className="text-[10px] font-bold uppercase tracking-wider text-slate-400">{i + 1}. {q.label}</dt>
            <dd className="mt-0.5 whitespace-pre-wrap text-slate-700">{employee.answers?.[q.key] || <span className="text-slate-400">No answer</span>}</dd>
          </div>
        ))}
        <div>
          <dt className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Overall job satisfaction</dt>
          <dd className="num mt-0.5 font-semibold text-navy-900">{employee.rating ?? '—'} / {definition.rating.max}</dd>
        </div>
        <div>
          <dt className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Issues marked</dt>
          <dd className="mt-0.5 text-slate-700">
            {definition.issues.filter((i) => employee.issues?.[i.key]).length === 0 ? <span className="text-slate-400">None</span> : (
              <ul className="space-y-0.5">
                {definition.issues.filter((i) => employee.issues?.[i.key]).map((i) => (
                  <li key={i.key}>
                    {i.label}{i.other && employee.issues_other_text ? ` (${employee.issues_other_text})` : ''}:{' '}
                    <span className={employee.issues[i.key] === 'negative' ? 'font-semibold text-rose-600' : 'font-semibold text-emerald-600'}>{employee.issues[i.key]}</span>
                  </li>
                ))}
              </ul>
            )}
          </dd>
        </div>
      </dl>
    </details>
  );
}

/** HR leaves the kiosk early: keep the form for later, or (while it is still a draft) throw it away. */
function LeaveDialog({ draft, busy, error, onSubmit, onCancel }) {
  const [mode, setMode] = useState('pause'); // pause | discard
  const choices = useMemo(() => [
    ['pause', 'Leave and continue later', 'The answers stay saved.'],
    ...(draft ? [['discard', 'Throw this form away', 'For a form started by mistake. This cannot be undone.']] : []),
  ], [draft]);
  return (
    <div className="fixed inset-0 z-[80] flex items-end justify-center bg-navy-900/60 p-3 sm:items-center" role="dialog" aria-modal="true" aria-label="Leave the exit interview">
      <div className="w-full max-w-md space-y-4 rounded-2xl bg-white p-5 shadow-2xl sm:p-6">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="font-display text-base font-semibold text-navy-900">HR only</h2>
            <p className="mt-0.5 text-xs text-slate-500">Type your password to leave this screen.</p>
          </div>
          <button type="button" onClick={onCancel} disabled={busy} aria-label="Stay on the form" className="rounded-lg p-1.5 text-slate-400 hover:bg-canvas hover:text-navy-900"><X className="h-4 w-4" /></button>
        </div>
        <div className="space-y-2">
          {choices.map(([value, title, text]) => (
            <label key={value} className={`flex cursor-pointer items-start gap-3 rounded-xl border px-3.5 py-3 ${mode === value ? 'border-navy-900 bg-canvas' : 'border-line'}`}>
              <input type="radio" name="leave-mode" className="mt-1" checked={mode === value} onChange={() => setMode(value)} />
              <span>
                <span className="flex items-center gap-1.5 text-sm font-semibold text-navy-900">{value === 'discard' && <Trash2 className="h-3.5 w-3.5 text-rose-500" />}{title}</span>
                <span className="block text-[11px] text-slate-500">{text}</span>
              </span>
            </label>
          ))}
        </div>
        <PasswordBox
          onSubmit={(password) => onSubmit(password, mode === 'discard')}
          busy={busy}
          error={error}
          action={mode === 'discard' ? 'Throw away the form' : 'Leave the form'}
        />
      </div>
    </div>
  );
}
