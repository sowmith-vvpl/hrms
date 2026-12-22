import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  FileText, PenLine, Languages, BriefcaseBusiness, Wallet, CalendarDays,
  MessageSquareText, StickyNote, User, X, BadgeCheck, ArrowLeftRight, Save,
  Loader2, AlertCircle, Send, UserPlus, Ban, CheckCircle2, Clock, History, Camera, Upload, Eye, Trash2,
} from 'lucide-react';
import { Footer } from '../components/Footer';
import {
  MAX_MONTHLY_SALARY, NEW_WALKIN_ID, STAGES, inr, stageTone,
} from '../data/types';
import { DECISION_LABELS, ROUNDS_MODULE } from '../data/rounds';
import { evalPackFor, parseSkillList, serializeSkillList } from '../data/evalPacks';
import { useBusinessUnit } from '../context/BusinessUnitContext';
import { Stars } from '../components/Stars';
import { toast } from '../components/ui';
import { usePermission } from '../context/PermissionContext';
import { useDepartments } from '../hooks/useDepartments';
import { recruitmentAPI } from '../services/api';
import { formatDateTime, openResume } from '../utils/candidateView';

const MIN_REASON = 3;
const RESUME_MAX_BYTES = 5 * 1024 * 1024;
const RESUME_TYPES = /^(application\/pdf|image\/(jpeg|png|webp|heic|heif))$/i;

// Form helpers: the API wants whole numbers and null instead of empty strings
const toNumberOrNull = (v) => {
  const n = parseInt(String(v ?? '').replace(/[^\d]/g, ''), 10);
  return Number.isFinite(n) ? n : null;
};
const textOrNull = (v) => {
  const t = String(v ?? '').trim();
  return t || null;
};
const asText = (v) => (v === null || v === undefined ? '' : String(v));

// Digits only, and no longer than a real monthly salary could be
const salaryDigits = (v) => v.replace(/[^\d]/g, '').slice(0, 8);
const salaryTooHigh = (v) => Number(v) > MAX_MONTHLY_SALARY;

const stageLabel = (id) => STAGES.find((s) => s.id === id)?.label ?? id;

const FIELD_LABELS = {
  full_name: 'Candidate name',
  phone: 'Phone number',
  department: 'Department',
  position: 'Position',
  referrer: 'Reference',
  expected_salary: 'Expected salary',
  previous_salary: 'Previous salary',
  approved_salary: 'Approved salary',
  approved_by: 'Approver',
  joining_date: 'Joining date',
  interview_date: 'Interview date',
  rating: 'Rating',
  assign_to: 'Next interviewer',
  reason: 'Reason',
};

// Turns the server's validation errors into "Field: problem" so people know what to fix
function describeSaveError(err) {
  const detail = err?.data?.detail;
  if (err?.status === 422 && Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((d) => {
        const key = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : '';
        const label = FIELD_LABELS[key] || (typeof key === 'string' ? key.replace(/_/g, ' ') : 'Field');
        const msg = String(d.msg || 'is not valid').replace(/^Value error, /, '');
        return `${label}: ${msg}`;
      })
      .join(' · ');
  }
  return err?.message || 'Something went wrong. Please try again.';
}

// ---- Blank starting points ----
const EMPTY_DETAILS = {
  name: '',
  phone: '',
  dept: '',
  position: '',
  reference: '',
  languages: [],
  otherSkill: '',
  reasonLeaving: '',
  previousSalary: '',
  expectedSalary: '',
};

const EMPTY_ROUND = {
  interviewDate: '',
  experience: '',
  review: '',
  overallFeedback: '',
  rating: null,
  remarks: '',
  note: '',
};

const EMPTY_FINAL = {
  approvedSalary: '',
  approvedBy: '',
  joiningDate: '',
  finalNotes: '',
};

const sheetJson = (details, round, final) => JSON.stringify({ details, round, final });

function openRoundOf(c) {
  if (!c || c.stage !== 'interviewing') return null;
  return (c.evaluations || []).find((e) => e.round_number === c.current_round && e.status !== 'completed') || null;
}

function fromServer(c) {
  const open = openRoundOf(c);
  const skills = parseSkillList(c.languages);
  return {
    details: {
      name: asText(c.full_name),
      phone: asText(c.phone),
      dept: asText(c.department),
      position: asText(c.position),
      reference: asText(c.referrer),
      languages: skills.selected,
      otherSkill: skills.otherText,
      reasonLeaving: asText(c.reason_for_leaving),
      previousSalary: asText(c.previous_salary),
      expectedSalary: asText(c.expected_salary),
    },
    round: open
      ? {
        interviewDate: asText(open.interview_date),
        experience: asText(open.experience),
        review: asText(open.review),
        overallFeedback: asText(open.overall_feedback),
        rating: open.rating ?? null,
        remarks: asText(open.remarks),
        note: asText(open.note),
      }
      : EMPTY_ROUND,
    final: {
      approvedSalary: asText(c.approved_salary),
      approvedBy: asText(c.approved_by),
      joiningDate: asText(c.joining_date),
      finalNotes: asText(c.final_notes),
    },
  };
}

const RATING_PILLS = [
  { v: 5, label: 'Exceptional', cls: 'bg-emerald-500 text-white shadow-lift' },
  { v: 4, label: 'Above Average', cls: 'bg-emerald-400 text-white' },
  { v: 3, label: 'Average', cls: 'bg-gold-500 text-navy-900' },
  { v: 2, label: 'Satisfactory', cls: 'bg-amber-400 text-navy-900' },
  { v: 1, label: 'Unsatisfactory', cls: 'bg-rose-500 text-white' },
];

// ==================== Small building blocks (module level so inputs keep focus) ====================

function ParamCard({
  n, icon: Icon, label, hint, children,
}) {
  return (
    <div className="rounded-2xl border border-line bg-white p-4 shadow-card transition-shadow duration-300 hover:shadow-lift sm:p-5">
      <div className="mb-3 flex items-center gap-3">
        {n && (
          <span className="num flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-navy-900 text-[11px] font-bold text-gold-400">
            {n}
          </span>
        )}
        <div className="min-w-0">
          <p className="truncate text-sm font-bold text-navy-900">{label}</p>
          {hint && <p className="text-[11px] text-slate-400">{hint}</p>}
        </div>
        <Icon className="ml-auto h-4 w-4 shrink-0 text-slate-300" />
      </div>
      {children}
    </div>
  );
}

function SectionTitle({ step, title, subtitle }) {
  return (
    <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex items-center gap-2">
        <span className="rounded-md bg-navy-900 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-gold-400">{step}</span>
        <h2 className="font-display text-base font-semibold text-navy-900 sm:text-lg">{title}</h2>
      </div>
      {subtitle && <p className="text-[11px] text-slate-500">{subtitle}</p>}
    </div>
  );
}

function SalaryInput({
  value, onChange, placeholder, disabled, tone = 'text-gold-700',
}) {
  return (
    <>
      <div className="relative">
        <span className="absolute left-3.5 top-1/2 -translate-y-1/2 text-sm font-semibold text-slate-400">₹</span>
        <input
          inputMode="numeric"
          className="input-base num pl-8 disabled:bg-slate-50 disabled:text-slate-600"
          value={value}
          onChange={(e) => onChange(salaryDigits(e.target.value))}
          placeholder={placeholder}
          disabled={disabled}
        />
      </div>
      {value && (
        <p className={`mt-1.5 text-right text-[11px] font-semibold ${salaryTooHigh(value) ? 'text-rose-600' : tone}`}>
          {salaryTooHigh(value) ? `Too high — maximum ${inr(MAX_MONTHLY_SALARY)} per month` : inr(Number(value))}
        </p>
      )}
    </>
  );
}

function PersonSelect({
  value, onChange, people, placeholder, excludeMe = false,
}) {
  const options = people.filter((p) => !(excludeMe && p.is_me));
  return (
    <select className="input-base" value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{placeholder}</option>
      {options.map((p) => (
        <option key={p.user_id} value={p.user_id}>{p.is_me ? `${p.label} — you` : p.label}</option>
      ))}
    </select>
  );
}

function NoInterviewersHint() {
  return (
    <p className="text-[11px] text-slate-500">
      Nobody can take interviews yet. Turn on &quot;Can take interviews&quot; for a role in System Administration → Role Permissions.
    </p>
  );
}

function ReasonBox({
  title, value, onChange, onCancel, onConfirm, busy, confirmLabel,
}) {
  return (
    <div className="rounded-xl border border-rose-200 bg-rose-50/60 p-3">
      <label className="text-[11px] font-semibold text-rose-800" htmlFor="reason-box">{title}</label>
      <textarea
        id="reason-box"
        rows={3}
        maxLength={2000}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="input-base mt-1.5 resize-none bg-white"
        placeholder="Why is this candidate not moving forward?"
      />
      <div className="mt-2 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <button onClick={onCancel} className="btn-ghost justify-center text-xs">Cancel</button>
        <button
          disabled={busy || value.trim().length < MIN_REASON}
          onClick={onConfirm}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-rose-600 px-3 py-2 text-xs font-semibold text-white transition-all hover:bg-rose-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Ban className="h-3.5 w-3.5" />} {confirmLabel}
        </button>
      </div>
    </div>
  );
}

function ReadField({ label, value }) {
  if (value === null || value === undefined || value === '') return null;
  return (
    <div className="min-w-0">
      <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">{label}</p>
      <p className="mt-1 whitespace-pre-wrap break-words text-sm text-navy-800">{value}</p>
    </div>
  );
}

function RoundSummary({ ev }) {
  const decision = ev.decision ? DECISION_LABELS[ev.decision] || ev.decision : null;
  const title = ev.round_number === 1 ? 'Earlier notes' : `Round ${ev.round_number}`;
  return (
    <div className="rounded-2xl border border-line bg-white p-4 shadow-card sm:p-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="text-sm font-bold text-navy-900">{title}</p>
          <p className="text-[11px] text-slate-500">
            {ev.interviewer_name ? `Interviewed by ${ev.interviewer_name}` : 'Interviewer not recorded'}
            {ev.interview_date ? ` · ${ev.interview_date}` : ''}
            {ev.completed_at ? ` · finished ${formatDateTime(ev.completed_at)}` : ''}
          </p>
        </div>
        {decision && (
          <span className={`badge w-fit ${ev.decision === 'reject' ? 'bg-rose-50 text-rose-700 ring-1 ring-rose-200' : 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200'}`}>
            {decision}
          </span>
        )}
      </div>
      {ev.rating !== null && ev.rating !== undefined && (
        <div className="mt-3 flex items-center gap-2">
          <Stars value={ev.rating} size="sm" />
          <span className="num text-xs font-bold text-navy-900">{ev.rating} / 5</span>
        </div>
      )}
      <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
        <ReadField label="Experience" value={ev.experience} />
        <ReadField label="Review of the candidate" value={ev.review} />
        <ReadField label="Overall feedback" value={ev.overall_feedback} />
        <ReadField label="Remarks" value={ev.remarks} />
        <ReadField label="Note" value={ev.note} />
      </div>
    </div>
  );
}

function historyText(h) {
  const actor = h.actor_name || 'Someone';
  const n = h.round_number;
  switch (h.action) {
    case 'CREATED': return `${actor} logged the walk-in`;
    case 'ALLOCATED':
    case 'NEXT_ROUND': return `${actor} allocated round ${n} to ${h.target_name}`;
    case 'REALLOCATED': return `${actor} re-allocated round ${n} to ${h.target_name}`;
    case 'SENT_TO_FINAL': return `${actor} finished round ${n} and sent the candidate to the final HR discussion`;
    case 'REJECTED': return `${actor} rejected the candidate${n && h.from_stage === 'interviewing' ? ` in round ${n}` : ''}`;
    case 'SELECTED': return `${actor} selected the candidate`;
    default: return `${actor}: ${h.action}`;
  }
}

// ==================== The sheet ====================

export function EvalForm({
  candidateId,
  onBack,
  onDirtyChange,
  onSaved,
}) {
  const { hasPermission } = usePermission();
  const { active: activeUnit } = useBusinessUnit();
  const canAllocate = hasPermission(ROUNDS_MODULE, 'allocate');
  // Same rule the server applies to a new walk-in that is rejected at once (Round 1)
  const canRejectNew = hasPermission(ROUNDS_MODULE, 'view_all') && hasPermission('recruitment', 'edit');
  const startsNew = candidateId === NEW_WALKIN_ID;

  const [cand, setCand] = useState(null);
  const [loadState, setLoadState] = useState(startsNew || !candidateId ? 'ready' : 'loading');
  const [loadError, setLoadError] = useState('');
  const [reloadTick, setReloadTick] = useState(0);

  const [details, setDetails] = useState(EMPTY_DETAILS);
  const [round, setRound] = useState(EMPTY_ROUND);
  const [final, setFinal] = useState(EMPTY_FINAL);
  const [baseline, setBaseline] = useState(() => sheetJson(EMPTY_DETAILS, EMPTY_ROUND, EMPTY_FINAL));
  const patchDetails = (p) => setDetails((d) => ({ ...d, ...p }));
  const patchRound = (p) => setRound((r) => ({ ...r, ...p }));
  const patchFinal = (p) => setFinal((f) => ({ ...f, ...p }));

  const [assignTo, setAssignTo] = useState(''); // HR: who takes the next round
  const [nextAssignee, setNextAssignee] = useState(''); // interviewer: who takes the round after theirs
  const [rejectMode, setRejectMode] = useState(null); // 'early' | 'round' | 'final'
  const [reason, setReason] = useState('');
  const [pendingResume, setPendingResume] = useState(null); // chosen for a walk-in that is not saved yet
  const [busy, setBusy] = useState('');
  const resumeFileRef = useRef(null);
  const resumeCameraRef = useRef(null);
  const inFlight = useRef(false); // blocks double-clicks so nothing is sent twice

  const applyServer = useCallback((c) => {
    const f = fromServer(c);
    setCand(c);
    setDetails(f.details);
    setRound(f.round);
    setFinal(f.final);
    setBaseline(sheetJson(f.details, f.round, f.final));
    setAssignTo('');
    setNextAssignee('');
    setRejectMode(null);
    setReason('');
    setPendingResume(null);
  }, []);

  // ---- Open an existing candidate ----
  useEffect(() => {
    if (startsNew || !candidateId) return undefined;
    let cancelled = false;
    setLoadState('loading');
    setLoadError('');
    recruitmentAPI
      .getCandidate(candidateId)
      .then((c) => {
        if (cancelled) return;
        applyServer(c);
        setLoadState('ready');
      })
      .catch((err) => {
        if (cancelled) return;
        setLoadError(err.message || 'Could not open this candidate');
        setLoadState('error');
      });
    return () => {
      cancelled = true;
    };
  }, [candidateId, startsNew, reloadTick, applyServer]);

  const isNew = !cand;
  const access = cand?.access || {};
  const stage = cand?.stage;
  const openRound = openRoundOf(cand);
  const editDetails = isNew || !!access.edit_details;

  // ---- Lists ----
  const { departments, fetchDepartments } = useDepartments();
  // Only HR editing the walk-in details needs the list (interviewers just read the saved value)
  useEffect(() => {
    if (editDetails) fetchDepartments(false);
  }, [editDetails, fetchDepartments]);
  // Saved candidate universe wins; new walk-ins follow the header Ops/Tech switcher
  const pack = useMemo(
    () => evalPackFor(cand?.business_unit || (startsNew ? activeUnit : null)),
    [cand?.business_unit, startsNew, activeUnit],
  );
  const isTechPack = pack.key === 'tech';
  const departmentNames = useMemo(() => {
    const names = (departments || []).filter((d) => d.is_active !== false).map((d) => d.department_name).filter(Boolean);
    if (details.dept && !names.includes(details.dept)) names.push(details.dept);
    return names;
  }, [departments, details.dept]);

  const [interviewers, setInterviewers] = useState([]);
  useEffect(() => {
    if (!canAllocate) return undefined;
    let cancelled = false;
    recruitmentAPI.getInterviewers()
      .then((list) => { if (!cancelled) setInterviewers(Array.isArray(list) ? list : []); })
      .catch(() => { if (!cancelled) setInterviewers([]); });
    return () => { cancelled = true; };
  }, [canAllocate]);

  const [approvers, setApprovers] = useState([]);
  useEffect(() => {
    if (!access.final) return undefined;
    let cancelled = false;
    recruitmentAPI.getApprovers()
      .then((list) => { if (!cancelled) setApprovers(Array.isArray(list) ? list : []); })
      .catch(() => { if (!cancelled) setApprovers([]); });
    return () => { cancelled = true; };
  }, [access.final]);
  const approverLabels = useMemo(() => {
    const labels = approvers.map((a) => a.label);
    if (final.approvedBy && !labels.includes(final.approvedBy)) labels.push(final.approvedBy);
    return labels;
  }, [approvers, final.approvedBy]);

  // ---- Unsaved changes ----
  const base = useMemo(() => JSON.parse(baseline), [baseline]);
  const detailsDirty = JSON.stringify(details) !== JSON.stringify(base.details);
  const roundDirty = JSON.stringify(round) !== JSON.stringify(base.round);
  const finalDirty = JSON.stringify(final) !== JSON.stringify(base.final);
  const dirty = loadState === 'ready' && !!candidateId && (detailsDirty || roundDirty || finalDirty);

  useEffect(() => {
    onDirtyChange?.(dirty);
  }, [dirty, onDirtyChange]);
  useEffect(() => () => onDirtyChange?.(false), [onDirtyChange]);

  // ---- Payloads ----
  const detailsPayload = () => {
    const payload = {
      full_name: details.name.trim(),
      phone: details.phone.trim(),
      department: textOrNull(details.dept),
      position: textOrNull(details.position),
      referrer: textOrNull(details.reference),
      languages: serializeSkillList(details.languages, details.otherSkill),
      expected_salary: toNumberOrNull(details.expectedSalary),
      previous_salary: toNumberOrNull(details.previousSalary),
      reason_for_leaving: textOrNull(details.reasonLeaving),
    };
    if (!payload.full_name) {
      toast('Enter the candidate name before saving', 'error');
      return null;
    }
    if (!payload.phone) {
      toast('Enter the candidate phone number before saving', 'error');
      return null;
    }
    if (isTechPack && (details.languages || []).includes('Other') && !String(details.otherSkill || '').trim()) {
      toast('Add the other tech skills, or turn off Other', 'error');
      return null;
    }
    const tooHigh = [['Previous salary', payload.previous_salary], ['Expected salary', payload.expected_salary]]
      .find(([, v]) => v !== null && v > MAX_MONTHLY_SALARY);
    if (tooHigh) {
      toast(`${tooHigh[0]} is too high. Enter the monthly amount in rupees (up to ${inr(MAX_MONTHLY_SALARY)}).`, 'error');
      return null;
    }
    return payload;
  };

  const roundPayload = () => ({
    interview_date: round.interviewDate || null,
    experience: textOrNull(round.experience),
    review: textOrNull(round.review),
    overall_feedback: textOrNull(round.overallFeedback),
    rating: round.rating ?? null,
    remarks: textOrNull(round.remarks),
    note: textOrNull(round.note),
  });

  const finalPayload = () => ({
    approved_salary: toNumberOrNull(final.approvedSalary),
    approved_by: textOrNull(final.approvedBy),
    joining_date: final.joiningDate || null,
    final_notes: textOrNull(final.finalNotes),
  });

  const personName = (id) => interviewers.find((p) => p.user_id === id)?.name || 'the selected person';

  // ---- Running an action ----
  const run = async (key, call, message) => {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(key);
    try {
      const result = await call();
      applyServer(result);
      onSaved?.(result);
      toast(typeof message === 'function' ? message(result) : message);
    } catch (err) {
      toast(describeSaveError(err), 'error');
    } finally {
      inFlight.current = false;
      setBusy('');
    }
  };

  // A new walk-in is saved first, then its resume is attached (the file needs the candidate's id).
  // If only the resume fails, the walk-in stays saved and HR is told to attach it again.
  const createWithResume = async (body) => {
    const created = await recruitmentAPI.createCandidate(body);
    if (!pendingResume) return created;
    try {
      return await recruitmentAPI.uploadResume(created.id, pendingResume);
    } catch (err) {
      toast(`Walk-in saved, but the resume was not uploaded: ${err.message || 'try again'}. Open the candidate to attach it.`, 'error');
      return created;
    }
  };

  const pickResume = (event) => {
    const file = event.target.files?.[0];
    event.target.value = ''; // lets the same file / a retaken photo be chosen again
    if (!file) return;
    if (!RESUME_TYPES.test(file.type)) {
      toast('Choose a PDF, or a JPEG / PNG / WebP photo of the resume', 'error');
      return;
    }
    if (file.size > RESUME_MAX_BYTES) {
      toast('The resume must be at most 5 MB', 'error');
      return;
    }
    if (isNew) {
      setPendingResume(file);
    } else {
      run('resume', () => recruitmentAPI.uploadResume(cand.id, file), 'Resume saved');
    }
  };

  const viewResume = async () => {
    try {
      await openResume(recruitmentAPI, cand.id);
    } catch (err) {
      toast(err.message || 'Could not open the resume', 'error');
    }
  };

  const removeResume = () => run('resume', () => recruitmentAPI.removeResume(cand.id), 'Resume removed');

  const saveWalkIn = () => {
    const payload = detailsPayload();
    if (!payload) return;
    if (isNew) {
      const who = assignTo;
      run(
        'walkin',
        () => createWithResume({ ...payload, assign_to: who || null }),
        (r) => (who ? `Walk-in saved · ${r.reference_no} · round 2 allocated to ${personName(who)}` : `Walk-in saved · ${r.reference_no}`),
      );
    } else {
      run('walkin', () => recruitmentAPI.updateCandidate(cand.id, payload), 'Walk-in details updated');
    }
  };

  const allocate = () => {
    if (!assignTo) {
      toast('Choose who takes the round', 'error');
      return;
    }
    if (detailsDirty) {
      toast('Save the walk-in details first', 'error');
      return;
    }
    const who = assignTo;
    run('allocate', () => recruitmentAPI.allocate(cand.id, who), `Round allocated to ${personName(who)}`);
  };

  const saveRoundNotes = () => {
    run('round-save', () => recruitmentAPI.saveRound(cand.id, roundPayload()), `Round ${cand.current_round} notes saved`);
  };

  const decide = (decision) => {
    const body = { ...roundPayload(), decision };
    if (decision === 'next') {
      if (!nextAssignee) {
        toast('Choose who takes the next round', 'error');
        return;
      }
      body.assign_to = nextAssignee;
    }
    if (decision === 'reject') body.reason = reason.trim();
    const who = nextAssignee;
    const messages = {
      final: 'Sent to the final HR discussion',
      next: `Next round allocated to ${personName(who)}`,
      reject: 'Candidate rejected',
    };
    run(`round-${decision}`, () => recruitmentAPI.decideRound(cand.id, body), messages[decision]);
  };

  const decideFinal = (decision) => {
    const body = { ...finalPayload() };
    if (body.approved_salary !== null && body.approved_salary > MAX_MONTHLY_SALARY) {
      toast(`Approved salary is too high (up to ${inr(MAX_MONTHLY_SALARY)} per month).`, 'error');
      return;
    }
    if (decision === 'select' && (body.approved_salary === null || !body.joining_date)) {
      toast('Enter the approved salary and joining date before selecting the candidate', 'error');
      return;
    }
    if (decision) body.decision = decision;
    if (decision === 'reject') body.reason = reason.trim();
    const messages = { select: 'Candidate selected', reject: 'Candidate rejected' };
    run(`final-${decision || 'save'}`, () => recruitmentAPI.finalDiscussion(cand.id, body), messages[decision] || 'Final discussion saved');
  };

  const rejectEarly = () => {
    if (isNew) {
      // Round 1: log the walk-in and close it as rejected in one step
      const payload = detailsPayload();
      if (!payload) return;
      if (assignTo) {
        toast('Clear "Who takes round 2?" first: a rejected candidate is not allocated a round', 'error');
        return;
      }
      run(
        'reject',
        () => createWithResume({ ...payload, reject_reason: reason.trim() }),
        (r) => `Walk-in logged and rejected · ${r.reference_no}`,
      );
      return;
    }
    run('reject', () => recruitmentAPI.reject(cand.id, reason.trim()), 'Candidate rejected');
  };

  // ==================== Rendering ====================

  if (!candidateId) {
    return (
      <div className="page-shell">
        <div className="card animate-fade-up flex flex-col items-center gap-3 p-8 text-center sm:p-14">
          <PenLine className="h-10 w-10 text-slate-300" />
          <p className="font-display text-lg font-semibold text-navy-900">No candidate selected</p>
          <p className="max-w-sm text-sm text-slate-500">
            Open a candidate from your list to see their evaluation sheet.
          </p>
        </div>
      </div>
    );
  }

  if (loadState !== 'ready') {
    return (
      <div className="page-shell">
        <div className="card animate-fade-up flex flex-col items-center gap-3 p-8 text-center sm:p-14">
          {loadState === 'loading' ? (
            <>
              <Loader2 className="h-9 w-9 animate-spin text-gold-600" />
              <p className="text-sm font-medium text-slate-500">Opening evaluation sheet…</p>
            </>
          ) : (
            <>
              <AlertCircle className="h-10 w-10 text-rose-400" />
              <p className="font-display text-lg font-semibold text-navy-900">Could not open this candidate</p>
              <p className="max-w-sm text-sm text-slate-500">{loadError}</p>
              <div className="flex gap-2">
                <button onClick={onBack} className="btn-ghost">Go back</button>
                <button onClick={() => setReloadTick((n) => n + 1)} className="btn-gold">Try again</button>
              </div>
            </>
          )}
        </div>
      </div>
    );
  }

  const rounds = [...(cand?.evaluations || [])].sort((a, b) => a.round_number - b.round_number);
  const history = cand?.history || [];
  const showFinal = stage === 'final-review' || stage === 'selected'
    || (stage === 'rejected' && (cand?.approved_salary || cand?.final_notes || cand?.joining_date));

  const statusLine = (() => {
    if (!cand) return 'New walk-in — not saved yet';
    if (stage === 'walk-in') return 'Waiting for HR to allocate round 2';
    if (stage === 'interviewing') return `Round ${cand.current_round} · with ${cand.assigned_to_name || '—'}`;
    if (stage === 'final-review') return 'Waiting for the final HR discussion';
    if (stage === 'selected') return 'Selected';
    if (stage === 'rejected') return 'Rejected';
    return stageLabel(stage);
  })();

  return (
    <>
      <div className="mx-auto w-full max-w-5xl space-y-5 p-4 sm:p-5 md:p-8">
        <div className="card animate-fade-up overflow-hidden">
          {/* Header */}
          <div className="relative overflow-hidden bg-navy-900 px-4 py-6 sm:px-6 sm:py-8 md:px-10">
            <div className="absolute -right-10 -top-10 h-44 w-44 rounded-full bg-gold-500/10 blur-2xl" />
            <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
              <div className="min-w-0">
                <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-gold-400">Vaibhav Vyapaar · Human Resources</p>
                <h1 className="mt-2 font-display text-lg font-semibold text-white sm:text-xl md:text-2xl">
                  Interview Feedback Form — Candidate Evaluation Sheet
                </h1>
                <p className="mt-1 text-xs text-slate-400">
                  Confidential · For internal use only · {pack.label} interview pack
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="badge max-w-full truncate bg-gold-500/15 text-gold-300 ring-1 ring-gold-500/30">
                  <FileText className="h-3 w-3 shrink-0" /> {cand ? cand.reference_no : 'New walk-in · Draft'}
                </span>
                <span className="badge bg-white/10 text-slate-200 ring-1 ring-white/15">{pack.label}</span>
                {cand && <span className={`badge ${stageTone[stage]}`}>{stageLabel(stage)}</span>}
              </div>
            </div>
            <p className="relative mt-4 flex items-center gap-2 text-xs font-semibold text-slate-300">
              <Clock className="h-3.5 w-3.5 text-gold-400" /> {statusLine}
            </p>
          </div>

          <div className="space-y-8 px-4 py-6 sm:px-6 md:px-10">
            {/* ===== Round 1: walk-in details (HR) ===== */}
            <section className="space-y-4">
              <SectionTitle
                step="Round 1"
                title="Walk-in details (HR)"
                subtitle={cand ? `Logged by ${cand.created_by_name || '—'} · ${formatDateTime(cand.created_at)}` : null}
              />
              {/* Resume: upload a PDF or photograph the paper resume */}
              {(isNew || cand?.has_resume || access.resume) && (
                <div className="flex flex-col gap-3 rounded-2xl border border-line bg-canvas/60 p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
                  <div className="flex min-w-0 items-center gap-3">
                    <FileText className="h-5 w-5 shrink-0 text-gold-600" />
                    <div className="min-w-0">
                      <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Resume</p>
                      <p className="truncate text-sm font-semibold text-navy-900">
                        {isNew
                          ? (pendingResume ? pendingResume.name : 'Not added yet')
                          : (cand.has_resume ? cand.resume_file : 'No resume uploaded')}
                      </p>
                      <p className="text-[11px] text-slate-400">PDF or a clear photo of the resume · up to 5 MB</p>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {!isNew && cand.has_resume && (
                      <button type="button" onClick={viewResume} className="btn-ghost inline-flex items-center gap-1.5 text-xs">
                        <Eye className="h-3.5 w-3.5" /> View
                      </button>
                    )}
                    {(isNew || access.resume) && (
                      <>
                        <input ref={resumeFileRef} type="file" accept="application/pdf,image/*" className="hidden" onChange={pickResume} />
                        <input ref={resumeCameraRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={pickResume} />
                        <button type="button" disabled={!!busy} onClick={() => resumeFileRef.current?.click()} className="btn-ghost inline-flex items-center gap-1.5 text-xs disabled:opacity-60">
                          {busy === 'resume' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
                          {(isNew ? pendingResume : cand.has_resume) ? 'Replace file' : 'Upload file'}
                        </button>
                        <button type="button" disabled={!!busy} onClick={() => resumeCameraRef.current?.click()} className="btn-ghost inline-flex items-center gap-1.5 text-xs disabled:opacity-60">
                          <Camera className="h-3.5 w-3.5" /> Take photo
                        </button>
                        {(isNew ? pendingResume : cand.has_resume) && (
                          <button
                            type="button"
                            disabled={!!busy}
                            onClick={isNew ? () => setPendingResume(null) : removeResume}
                            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50 disabled:opacity-60"
                          >
                            <Trash2 className="h-3.5 w-3.5" /> Remove
                          </button>
                        )}
                      </>
                    )}
                  </div>
                </div>
              )}
              <div className="grid grid-cols-1 gap-4 rounded-2xl border border-line bg-canvas/60 p-4 sm:grid-cols-2 sm:p-5">
                <label className="min-w-0">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Candidate Name</span>
                  <input
                    className="input-base mt-1 disabled:bg-slate-50 disabled:text-slate-600"
                    value={details.name}
                    onChange={(e) => patchDetails({ name: e.target.value })}
                    placeholder="Full name"
                    autoComplete="off"
                    disabled={!editDetails}
                  />
                </label>
                <label className="min-w-0">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Phone</span>
                  <input
                    className="input-base num mt-1 disabled:bg-slate-50 disabled:text-slate-600"
                    inputMode="tel"
                    value={details.phone}
                    onChange={(e) => patchDetails({ phone: e.target.value.replace(/[^\d+\s-]/g, '') })}
                    placeholder="Mobile number"
                    autoComplete="off"
                    disabled={!editDetails}
                  />
                </label>
                <label className="min-w-0">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Department</span>
                  <select
                    className="input-base mt-1 disabled:bg-slate-50 disabled:text-slate-600"
                    value={details.dept}
                    onChange={(e) => patchDetails({ dept: e.target.value })}
                    disabled={!editDetails}
                  >
                    <option value="">Select department…</option>
                    {departmentNames.map((n) => (
                      <option key={n} value={n}>{n}</option>
                    ))}
                  </select>
                  {editDetails && departmentNames.length === 0 && (
                    <span className="mt-1 block text-[11px] text-slate-500">
                      No departments yet. Add them from Team Management → Manage Departments.
                    </span>
                  )}
                </label>
                <label className="min-w-0">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Position Applied</span>
                  <input
                    className="input-base mt-1 disabled:bg-slate-50 disabled:text-slate-600"
                    value={details.position}
                    onChange={(e) => patchDetails({ position: e.target.value })}
                    placeholder="e.g. Collections Executive"
                    autoComplete="off"
                    disabled={!editDetails}
                  />
                </label>
              </div>

              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <ParamCard n={1} icon={User} label="Reference" hint="Source / referral name">
                  <input
                    className="input-base disabled:bg-slate-50 disabled:text-slate-600"
                    value={details.reference}
                    onChange={(e) => patchDetails({ reference: e.target.value })}
                    placeholder="e.g. Employee referral — S. Iyer"
                    disabled={!editDetails}
                  />
                </ParamCard>
                <ParamCard n={2} icon={Languages} label={pack.skills.label} hint={pack.skills.hint}>
                  <div className="flex flex-wrap gap-1.5">
                    {pack.skills.options.map((l) => {
                      const on = details.languages.includes(l);
                      return (
                        <button
                          key={l}
                          type="button"
                          disabled={!editDetails}
                          onClick={() => patchDetails({
                            languages: on ? details.languages.filter((x) => x !== l) : [...details.languages, l],
                            ...(l === 'Other' && on ? { otherSkill: '' } : {}),
                          })}
                          className={`rounded-full px-3 py-1.5 text-xs font-semibold transition-all duration-200 disabled:cursor-default ${
                            on
                              ? 'bg-navy-900 text-gold-400 shadow-card'
                              : 'border border-line bg-canvas text-slate-500 hover:border-gold-500/50 hover:text-navy-900'
                          }`}
                        >
                          {l}
                        </button>
                      );
                    })}
                  </div>
                  {pack.skills.allowOther && details.languages.includes('Other') && (
                    <input
                      className="input-base mt-2 disabled:bg-slate-50 disabled:text-slate-600"
                      value={details.otherSkill}
                      onChange={(e) => patchDetails({ otherSkill: e.target.value })}
                      placeholder={pack.skills.otherPlaceholder}
                      disabled={!editDetails}
                      maxLength={100}
                      aria-label="Other tech languages or skills"
                    />
                  )}
                </ParamCard>
                <div className="md:col-span-2">
                  <ParamCard n={3} icon={ArrowLeftRight} label="Reason for Leaving Previous Company">
                    <input
                      className="input-base disabled:bg-slate-50 disabled:text-slate-600"
                      value={details.reasonLeaving}
                      onChange={(e) => patchDetails({ reasonLeaving: e.target.value })}
                      placeholder="e.g. Contract ended; seeking permanent role"
                      disabled={!editDetails}
                    />
                  </ParamCard>
                </div>
                <ParamCard n={4} icon={Wallet} label="Previous Salary" hint="₹ per month">
                  <SalaryInput
                    value={details.previousSalary}
                    onChange={(v) => patchDetails({ previousSalary: v })}
                    placeholder="27,800"
                    disabled={!editDetails}
                    tone="text-emerald-600"
                  />
                </ParamCard>
                <ParamCard n={5} icon={Wallet} label="Expected Salary" hint="₹ per month">
                  <SalaryInput
                    value={details.expectedSalary}
                    onChange={(v) => patchDetails({ expectedSalary: v })}
                    placeholder="35,000"
                    disabled={!editDetails}
                  />
                </ParamCard>
              </div>

              {/* Round 1 actions */}
              {(isNew || (editDetails && detailsDirty) || access.allocate || (access.reject && stage !== 'final-review')) && (
                <div className="space-y-3 rounded-2xl border border-line bg-canvas/70 p-4">
                  {(isNew || access.allocate) && canAllocate && (
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_auto] sm:items-end">
                      <label className="min-w-0">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                          {stage === 'interviewing'
                            ? `Re-allocate round ${cand.current_round} (now with ${cand.assigned_to_name})`
                            : 'Who takes round 2?'}
                        </span>
                        <div className="mt-1">
                          <PersonSelect
                            value={assignTo}
                            onChange={setAssignTo}
                            people={interviewers}
                            placeholder={isNew ? 'Allocate later' : 'Choose a person…'}
                          />
                        </div>
                      </label>
                      {!isNew && (
                        <button
                          onClick={allocate}
                          disabled={!!busy || !assignTo}
                          className="btn-gold justify-center disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          {busy === 'allocate' ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserPlus className="h-4 w-4" />}
                          {stage === 'interviewing' ? 'Re-allocate' : 'Allocate'}
                        </button>
                      )}
                    </div>
                  )}
                  {(isNew || access.allocate) && canAllocate && interviewers.length === 0 && <NoInterviewersHint />}

                  <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:justify-end">
                    {(isNew ? canRejectNew : (access.reject && stage !== 'final-review')) && rejectMode !== 'early' && (
                      <button
                        onClick={() => { setRejectMode('early'); setReason(''); }}
                        disabled={!!busy}
                        className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700 transition-all hover:bg-rose-100 disabled:opacity-50"
                      >
                        <Ban className="h-3.5 w-3.5" /> Reject candidate…
                      </button>
                    )}
                    {(isNew || (editDetails && detailsDirty)) && (
                      <button
                        onClick={saveWalkIn}
                        disabled={!!busy}
                        className="btn-gold justify-center disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {busy === 'walkin' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
                        {isNew ? 'Save Walk-In' : 'Save walk-in details'}
                      </button>
                    )}
                  </div>
                  {rejectMode === 'early' && (
                    <ReasonBox
                      title="Reason for rejection (required)"
                      value={reason}
                      onChange={setReason}
                      onCancel={() => setRejectMode(null)}
                      onConfirm={rejectEarly}
                      busy={busy === 'reject'}
                      confirmLabel="Confirm rejection"
                    />
                  )}
                </div>
              )}
            </section>

            {/* ===== Interview rounds ===== */}
            {cand && rounds.length > 0 && (
              <section className="space-y-4">
                <SectionTitle step="Rounds" title="Interview rounds" subtitle={`Up to round ${cand.max_rounds}`} />
                {rounds.map((ev) => {
                  const isOpen = openRound && ev.round_number === openRound.round_number;
                  if (!isOpen) return <RoundSummary key={ev.id} ev={ev} />;
                  if (!access.work_round) {
                    return (
                      <div key={ev.id} className="flex items-start gap-3 rounded-2xl border-2 border-dashed border-line bg-canvas/50 p-4 sm:p-5">
                        <Clock className="mt-0.5 h-5 w-5 shrink-0 text-gold-600" />
                        <div className="min-w-0">
                          <p className="text-sm font-bold text-navy-900">Round {ev.round_number} — waiting for {cand.assigned_to_name}</p>
                          <p className="text-[11px] text-slate-500">
                            Allocated by {ev.assigned_by_name || '—'} · {formatDateTime(ev.assigned_at)}
                          </p>
                        </div>
                      </div>
                    );
                  }
                  return (
                    <div key={ev.id} className="space-y-4 rounded-2xl border-2 border-gold-500/40 bg-gold-500/[0.03] p-4 sm:p-5">
                      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
                        <p className="text-sm font-bold text-navy-900">Round {ev.round_number} — your interview</p>
                        <p className="text-[11px] text-slate-500">Allocated by {ev.assigned_by_name || '—'} · {formatDateTime(ev.assigned_at)}</p>
                      </div>
                      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                        <ParamCard icon={CalendarDays} label="Date of Interview">
                          <input
                            type="date"
                            className="input-base num"
                            value={round.interviewDate}
                            onChange={(e) => patchRound({ interviewDate: e.target.value })}
                          />
                        </ParamCard>
                        <ParamCard icon={BriefcaseBusiness} label={pack.experience.label} hint={pack.experience.hint}>
                          <textarea
                            rows={2}
                            className="input-base resize-none"
                            value={round.experience}
                            onChange={(e) => patchRound({ experience: e.target.value })}
                            placeholder={pack.experience.placeholder}
                          />
                        </ParamCard>
                        <div className="md:col-span-2">
                          <ParamCard icon={FileText} label={pack.review.label} hint={pack.review.hint}>
                            <textarea
                              rows={3}
                              className="input-base resize-none"
                              value={round.review}
                              onChange={(e) => patchRound({ review: e.target.value })}
                              placeholder={pack.review.placeholder}
                            />
                          </ParamCard>
                        </div>
                        <div className="md:col-span-2">
                          <ParamCard icon={MessageSquareText} label={pack.overallFeedback.label}>
                            <textarea
                              rows={3}
                              className="input-base resize-none"
                              value={round.overallFeedback}
                              onChange={(e) => patchRound({ overallFeedback: e.target.value })}
                              placeholder={pack.overallFeedback.placeholder}
                            />
                          </ParamCard>
                        </div>
                        <div className="md:col-span-2">
                          <ParamCard icon={BadgeCheck} label="Rating" hint="Your rating for this round">
                            <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center sm:justify-between">
                              <Stars value={round.rating} onChange={(n) => patchRound({ rating: n })} />
                              <div className="flex flex-wrap gap-1.5">
                                {RATING_PILLS.map((r) => {
                                  const on = Math.round(round.rating ?? 0) === r.v;
                                  return (
                                    <button
                                      key={r.v}
                                      onClick={() => patchRound({ rating: r.v })}
                                      className={`num rounded-full px-3 py-1.5 text-[11px] font-bold transition-all duration-200 ${
                                        on ? r.cls : 'border border-line bg-canvas text-slate-500 hover:border-gold-500/50 hover:text-navy-900'
                                      }`}
                                    >
                                      {r.v} — {r.label}
                                    </button>
                                  );
                                })}
                              </div>
                            </div>
                          </ParamCard>
                        </div>
                        <ParamCard icon={PenLine} label={pack.remarks.label}>
                          <textarea
                            rows={3}
                            className="input-base resize-none"
                            value={round.remarks}
                            onChange={(e) => patchRound({ remarks: e.target.value })}
                            placeholder={pack.remarks.placeholder}
                          />
                        </ParamCard>
                        <ParamCard icon={StickyNote} label={pack.note.label}>
                          <textarea
                            rows={3}
                            className="input-base resize-none"
                            value={round.note}
                            onChange={(e) => patchRound({ note: e.target.value })}
                            placeholder={pack.note.placeholder}
                          />
                        </ParamCard>
                      </div>

                      {/* Round decision */}
                      <div className="space-y-3 rounded-xl border border-line bg-white p-4">
                        <p className="text-xs font-bold uppercase tracking-wider text-slate-500">When you are done with the interview</p>
                        <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
                          <button
                            onClick={saveRoundNotes}
                            disabled={!!busy || !roundDirty}
                            className="btn-ghost justify-center disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {busy === 'round-save' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />} Save notes
                          </button>
                          <button
                            onClick={() => decide('final')}
                            disabled={!!busy}
                            className="btn-gold justify-center disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {busy === 'round-final' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />} Send to Final HR Discussion
                          </button>
                          {rejectMode !== 'round' && (
                            <button
                              onClick={() => { setRejectMode('round'); setReason(''); }}
                              disabled={!!busy}
                              className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700 transition-all hover:bg-rose-100 disabled:opacity-50"
                            >
                              <Ban className="h-3.5 w-3.5" /> Reject…
                            </button>
                          )}
                        </div>
                        {access.next_round && (
                          <div className="grid grid-cols-1 gap-2 border-t border-line pt-3 sm:grid-cols-[1fr_auto] sm:items-end">
                            <label className="min-w-0">
                              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                                Or allocate round {cand.current_round + 1} to
                              </span>
                              <div className="mt-1">
                                <PersonSelect
                                  value={nextAssignee}
                                  onChange={setNextAssignee}
                                  people={interviewers}
                                  placeholder="Choose a person…"
                                  excludeMe
                                />
                              </div>
                            </label>
                            <button
                              onClick={() => decide('next')}
                              disabled={!!busy || !nextAssignee}
                              className="btn-ghost justify-center disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              {busy === 'round-next' ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserPlus className="h-4 w-4" />} Allocate next round
                            </button>
                          </div>
                        )}
                        {access.next_round && interviewers.filter((p) => !p.is_me).length === 0 && <NoInterviewersHint />}
                        {!access.next_round && cand.current_round >= cand.max_rounds && (
                          <p className="text-[11px] text-slate-500">This is the last round allowed.</p>
                        )}
                        {rejectMode === 'round' && (
                          <ReasonBox
                            title="Reason for rejection (required)"
                            value={reason}
                            onChange={setReason}
                            onCancel={() => setRejectMode(null)}
                            onConfirm={() => decide('reject')}
                            busy={busy === 'round-reject'}
                            confirmLabel="Reject in this round"
                          />
                        )}
                      </div>
                    </div>
                  );
                })}
              </section>
            )}

            {/* ===== Final HR discussion ===== */}
            {cand && showFinal && (
              <section className="space-y-4">
                <SectionTitle step="Final" title="Final HR discussion" subtitle="Salary, timings, culture and joining" />
                {stage === 'final-review' && access.final ? (
                  <div className="space-y-4">
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                      <ParamCard icon={Wallet} label="Salary Approved" hint="Approved ₹ per month">
                        <SalaryInput
                          value={final.approvedSalary}
                          onChange={(v) => patchFinal({ approvedSalary: v })}
                          placeholder="Approved ₹"
                        />
                      </ParamCard>
                      <ParamCard icon={User} label="Approved By">
                        <select
                          className="input-base"
                          value={final.approvedBy}
                          onChange={(e) => patchFinal({ approvedBy: e.target.value })}
                        >
                          <option value="">Select approver…</option>
                          {approverLabels.map((a) => (
                            <option key={a} value={a}>{a}</option>
                          ))}
                        </select>
                      </ParamCard>
                      <ParamCard icon={CalendarDays} label="Proposed Joining Date">
                        <input
                          type="date"
                          className="input-base num"
                          value={final.joiningDate}
                          onChange={(e) => patchFinal({ joiningDate: e.target.value })}
                        />
                      </ParamCard>
                      <ParamCard icon={MessageSquareText} label="Timings, Culture & Other Points">
                        <textarea
                          rows={3}
                          className="input-base resize-none"
                          value={final.finalNotes}
                          onChange={(e) => patchFinal({ finalNotes: e.target.value })}
                          placeholder="Shift timings, culture fit, anything agreed…"
                        />
                      </ParamCard>
                    </div>
                    <div className="flex flex-col gap-2 rounded-xl border border-line bg-canvas/70 p-4 sm:flex-row sm:flex-wrap sm:justify-end">
                      <button
                        onClick={() => decideFinal(undefined)}
                        disabled={!!busy || !finalDirty}
                        className="btn-ghost justify-center disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {busy === 'final-save' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />} Save
                      </button>
                      {rejectMode !== 'final' && (
                        <button
                          onClick={() => { setRejectMode('final'); setReason(''); }}
                          disabled={!!busy}
                          className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700 transition-all hover:bg-rose-100 disabled:opacity-50"
                        >
                          <Ban className="h-3.5 w-3.5" /> Not accepted — reject…
                        </button>
                      )}
                      <button
                        onClick={() => decideFinal('select')}
                        disabled={!!busy}
                        className="btn-gold justify-center disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {busy === 'final-select' ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />} Accepted — mark Selected
                      </button>
                    </div>
                    {rejectMode === 'final' && (
                      <ReasonBox
                        title="Reason for rejection (required)"
                        value={reason}
                        onChange={setReason}
                        onCancel={() => setRejectMode(null)}
                        onConfirm={() => decideFinal('reject')}
                        busy={busy === 'final-reject'}
                        confirmLabel="Confirm rejection"
                      />
                    )}
                  </div>
                ) : stage === 'final-review' ? (
                  <div className="flex items-start gap-3 rounded-2xl border-2 border-dashed border-line bg-canvas/50 p-4 sm:p-5">
                    <Clock className="mt-0.5 h-5 w-5 shrink-0 text-gold-600" />
                    <p className="text-sm font-bold text-navy-900">Waiting for HR&apos;s final discussion</p>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-3 rounded-2xl border border-line bg-white p-4 shadow-card sm:grid-cols-2 sm:p-5">
                    <ReadField label="Salary approved" value={cand.approved_salary !== null && cand.approved_salary !== undefined ? inr(cand.approved_salary) : null} />
                    <ReadField label="Approved by" value={cand.approved_by} />
                    <ReadField label="Joining date" value={cand.joining_date} />
                    <ReadField label="Timings, culture & other points" value={cand.final_notes} />
                  </div>
                )}
              </section>
            )}

            {/* ===== Rejection ===== */}
            {stage === 'rejected' && cand?.rejection_reason && (
              <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4">
                <p className="text-[10px] font-bold uppercase tracking-wider text-rose-700">Reason for rejection</p>
                <p className="mt-1 whitespace-pre-wrap break-words text-sm text-rose-900">{cand.rejection_reason}</p>
              </div>
            )}

            {/* ===== History ===== */}
            {history.length > 0 && (
              <section className="space-y-3">
                <SectionTitle step="History" title="What happened so far" />
                <ol className="space-y-2">
                  {history.map((h) => (
                    <li key={h.id} className="flex gap-3 rounded-xl border border-line bg-white px-3 py-2.5 shadow-card sm:px-4">
                      <History className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
                      <div className="min-w-0">
                        <p className="text-sm text-navy-900">{historyText(h)}</p>
                        <p className="text-[11px] text-slate-500">
                          {formatDateTime(h.created_at)}{h.actor_role ? ` · ${h.actor_role}` : ''}
                        </p>
                        {h.notes && <p className="mt-1 whitespace-pre-wrap break-words text-xs text-slate-600">{h.notes}</p>}
                      </div>
                    </li>
                  ))}
                </ol>
              </section>
            )}
          </div>

          {/* Footer */}
          <div className="flex flex-col gap-3 border-t border-line bg-canvas/70 px-4 py-5 sm:flex-row sm:items-center sm:justify-between sm:px-6 md:px-10">
            <p className="text-[11px] text-slate-400">
              Sheet status: <span className="font-bold">{statusLine}{dirty ? ' · unsaved changes' : ''}</span>
            </p>
            <button onClick={onBack} className="btn-ghost w-full justify-center sm:w-auto">
              <X className="h-4 w-4" /> Close
            </button>
          </div>
        </div>
      </div>
      <Footer />
    </>
  );
}
