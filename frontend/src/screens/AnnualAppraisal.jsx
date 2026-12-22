import { useEffect, useMemo, useState } from 'react';
import { Loader2, Printer, Save, Send } from 'lucide-react';
import { Footer } from '../components/Footer';
import { confirmDialog, toast } from '../components/ui';
import { usePermission } from '../context/PermissionContext';
import { APPRAISAL_AREAS, RATING_SCALE, STATUS_LABEL } from '../data/annualAppraisal';
import { annualAppraisalAPI } from '../services/api';

function emptyForm() {
  const ratings = {};
  APPRAISAL_AREAS.forEach(({ key }) => {
    ratings[key] = { employee_rating: '', achievements: '', manager_rating: '', manager_remarks: '' };
  });
  return {
    ratings,
    employee_overall_rating: '',
    employee_overall_justification: '',
    manager_overall_rating: '',
    manager_overall_remarks: '',
    management_overall_rating: '',
    management_overall_remarks: '',
    accomplishments_employee: ['', '', '', ''],
    improvements_employee: ['', '', '', ''],
    actions_employee: ['', '', '', ''],
    goals_employee: ['', '', '', ''],
    accomplishments_manager: '',
    improvements_manager: '',
    actions_manager: '',
    goals_manager: '',
  };
}

function mergeForm(form) {
  const base = emptyForm();
  if (!form) return base;
  return {
    ...base,
    ...form,
    ratings: { ...base.ratings, ...(form.ratings || {}) },
    accomplishments_employee: form.accomplishments_employee || base.accomplishments_employee,
    improvements_employee: form.improvements_employee || base.improvements_employee,
    actions_employee: form.actions_employee || base.actions_employee,
    goals_employee: form.goals_employee || base.goals_employee,
  };
}

function RatingSelect({ value, onChange, disabled }) {
  return (
    <select className="input-base w-full" value={value || ''} disabled={disabled} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : '')}>
      <option value="">Select rating</option>
      {RATING_SCALE.map((r) => (
        <option key={r.scale} value={r.scale}>{r.scale} — {r.rating}</option>
      ))}
    </select>
  );
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function printAppraisal(profile, appraisal) {
  const w = window.open('', '_blank', 'width=900,height=700');
  if (!w) {
    toast('Allow pop-ups to print the appraisal', 'error');
    return;
  }
  const form = mergeForm(appraisal.form);
  const rows = APPRAISAL_AREAS.map((area) => {
    const r = form.ratings[area.key] || {};
    return `<tr><td>${escapeHtml(area.title)}</td><td>${escapeHtml(r.employee_rating || '')}</td><td>${escapeHtml(r.achievements || '')}</td><td>${escapeHtml(r.manager_rating || '')}</td><td>${escapeHtml(r.manager_remarks || '')}</td></tr>`;
  }).join('');
  w.document.write(`<!doctype html><html><head><title>${escapeHtml(profile?.full_name || 'Appraisal')}</title>
    <style>body{font-family:Arial,sans-serif;padding:24px;color:#0f172a}table{width:100%;border-collapse:collapse}td,th{border:1px solid #cbd5e1;padding:8px;text-align:left;font-size:12px}h1{margin:0 0 8px}</style>
    </head><body>
    <h1>Annual Appraisal — ${escapeHtml(appraisal.cycle_label || '')}</h1>
    <p>${escapeHtml(profile?.full_name || appraisal.employee_name)} · ${escapeHtml(profile?.employee_id || appraisal.employee_id)} · ${escapeHtml(profile?.department || appraisal.department || '')}</p>
    <p>Status: ${escapeHtml(STATUS_LABEL[appraisal.status] || appraisal.status)}</p>
    <table><thead><tr><th>Area</th><th>Self</th><th>Achievements</th><th>Manager</th><th>Remarks</th></tr></thead><tbody>${rows}</tbody></table>
    <h3>Overall</h3>
    <p>Employee: ${escapeHtml(form.employee_overall_rating || '')} — ${escapeHtml(form.employee_overall_justification || '')}</p>
    <p>Manager: ${escapeHtml(form.manager_overall_rating || '')} — ${escapeHtml(form.manager_overall_remarks || '')}</p>
    <p>Management: ${escapeHtml(form.management_overall_rating || '')} — ${escapeHtml(form.management_overall_remarks || '')}</p>
    </body></html>`);
  w.document.close();
  w.focus();
  w.print();
}

export function AnnualAppraisal() {
  const { hasPermission } = usePermission();
  const canFill = hasPermission('annualAppraisal', 'fill');
  const canReview = hasPermission('annualAppraisal', 'review');
  const canManage = hasPermission('annualAppraisal', 'manage');
  const tabs = useMemo(() => {
    const list = [{ id: 'mine', label: 'My Appraisal' }];
    if (canReview || canManage) list.push({ id: 'team', label: canManage ? 'All Employees' : 'My Team' });
    if (canManage) list.push({ id: 'admin', label: 'Command Center' });
    return list;
  }, [canReview, canManage]);

  const [tab, setTab] = useState('mine');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [mine, setMine] = useState(null);
  const [form, setForm] = useState(emptyForm());
  const [team, setTeam] = useState([]);
  const [review, setReview] = useState(null);
  const [monitor, setMonitor] = useState(null);
  const [windowForm, setWindowForm] = useState({ startDate: '', endDate: '', label: '' });

  const loadMine = async () => {
    const data = await annualAppraisalAPI.me();
    setMine(data);
    setForm(mergeForm(data?.appraisal?.form));
  };

  const loadTeam = async () => {
    if (!(canReview || canManage)) return;
    const data = await annualAppraisalAPI.team();
    setTeam(data.people || []);
  };

  const loadMonitor = async () => {
    if (!canManage) return;
    const data = await annualAppraisalAPI.monitor();
    setMonitor(data);
    setWindowForm({
      startDate: data.window?.startDate || '',
      endDate: data.window?.endDate || '',
      label: data.window?.label || '',
    });
  };

  useEffect(() => {
    (async () => {
      setLoading(true);
      try {
        await Promise.all([loadMine(), loadTeam(), loadMonitor()]);
      } catch (err) {
        toast(err.message || 'Could not load annual appraisal', 'error');
      } finally {
        setLoading(false);
      }
    })();
  }, [canReview, canManage]);

  const appraisal = mine?.appraisal;
  const windowOpen = mine?.window?.open !== false;
  const ownEditable = Boolean(canFill && appraisal && ['draft', 'not_started'].includes(appraisal.status) && windowOpen);
  const showManager = Boolean(appraisal?.released_to_employee || review);

  const saveMine = async (submit) => {
    if (submit) {
      const ok = await confirmDialog({
        title: 'Submit annual appraisal?',
        message: 'After submit the form is locked.',
        confirmLabel: 'Submit',
        tone: 'default',
      });
      if (!ok) return;
    }
    setSaving(true);
    try {
      await annualAppraisalAPI.saveMe(form, submit);
      toast(submit ? 'Appraisal submitted' : 'Draft saved');
      await loadMine();
      await loadTeam();
    } catch (err) {
      toast(err.message || 'Could not save appraisal', 'error');
    } finally {
      setSaving(false);
    }
  };

  const openReview = async (person) => {
    try {
      const data = await annualAppraisalAPI.person(person.employee_profile_id);
      setReview({ ...data, form: mergeForm(data.appraisal?.form) });
      setTab('team');
    } catch (err) {
      toast(err.message || 'Could not open appraisal', 'error');
    }
  };

  const saveReview = async (submit) => {
    if (!review) return;
    setSaving(true);
    try {
      await annualAppraisalAPI.review(review.profile.id, review.form, submit);
      toast(submit ? 'Manager review submitted' : 'Review draft saved');
      const data = await annualAppraisalAPI.person(review.profile.id);
      setReview({ ...data, form: mergeForm(data.appraisal?.form) });
      await loadTeam();
      await loadMonitor();
    } catch (err) {
      toast(err.message || 'Could not save review', 'error');
    } finally {
      setSaving(false);
    }
  };

  const finalizeReview = async () => {
    if (!review) return;
    setSaving(true);
    try {
      await annualAppraisalAPI.finalize(review.profile.id, review.form);
      toast('Appraisal finalized');
      const data = await annualAppraisalAPI.person(review.profile.id);
      setReview({ ...data, form: mergeForm(data.appraisal?.form) });
      await loadTeam();
      await loadMonitor();
    } catch (err) {
      toast(err.message || 'Could not finalize', 'error');
    } finally {
      setSaving(false);
    }
  };

  const releaseOne = async (person) => {
    try {
      await annualAppraisalAPI.release(person.employee_profile_id, true);
      toast('Feedback released to employee');
      await loadTeam();
      await loadMonitor();
    } catch (err) {
      toast(err.message || 'Could not release feedback', 'error');
    }
  };

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center text-slate-500">
        <Loader2 className="mr-2 h-5 w-5 animate-spin" /> Loading annual appraisal…
      </div>
    );
  }

  const activeForm = review ? review.form : form;
  const setActiveForm = review ? (next) => setReview((r) => ({ ...r, form: next })) : setForm;
  const reviewing = Boolean(review);
  const managerEditable = reviewing && (canReview || canManage) && ['submitted', 'manager_reviewed'].includes(review.appraisal?.status);
  const managementEditable = reviewing && canManage && ['submitted', 'manager_reviewed'].includes(review.appraisal?.status);

  return (
    <>
      <div className="page-shell">
        <div className="animate-fade-up">
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">People</p>
          <h1 className="mt-1 font-display text-2xl font-semibold text-navy-900 md:text-3xl">Annual Appraisal</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            {mine?.window?.label || 'Annual Appraisal'} · {windowOpen ? 'Window is open' : 'Window is closed'}
            {mine?.window?.startDate ? ` · ${mine.window.startDate} to ${mine.window.endDate || '—'}` : ''}
          </p>
        </div>

        <div className="flex gap-1 overflow-x-auto rounded-xl border border-line bg-white p-1 shadow-card">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => { setTab(t.id); if (t.id !== 'team') setReview(null); }}
              className={`rounded-lg px-3 py-2 text-xs font-semibold ${tab === t.id ? 'bg-navy-900 text-white' : 'text-slate-500'}`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {tab === 'mine' && (
          <div className="space-y-4">
            {!mine?.profile ? (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
                {mine?.reason === 'no_employee_id' && 'Your login has no Employee ID. Ask HR to set it on your staff account.'}
                {mine?.reason === 'no_directory_record' && 'No Employee Directory record matches your Employee ID.'}
                {mine?.reason === 'other_universe' && 'Your employee record is in the other business unit. Switch Ops / Tech, or ask HR.'}
                {!mine?.reason && 'Your HRMS login is not linked to an Employee Directory record. Ask HR to set your Employee ID on your staff account.'}
              </div>
            ) : (
              <>
                <div className="rounded-xl border border-line bg-white p-4 shadow-card">
                  <p className="text-sm font-semibold text-navy-900">{mine.profile.full_name}</p>
                  <p className="text-xs text-slate-500">
                    {mine.profile.employee_id} · {mine.profile.designation || '—'} · {mine.profile.department || '—'}
                    {mine.profile.manager ? ` · Manager: ${mine.profile.manager.full_name}` : ''}
                  </p>
                  <p className="mt-2 text-xs font-semibold text-slate-600">Status: {STATUS_LABEL[appraisal?.status] || appraisal?.status}</p>
                  {!windowOpen && ['draft', 'not_started'].includes(appraisal?.status) && (
                    <p className="mt-1 text-xs text-amber-700">The appraisal window is closed, so the form is locked.</p>
                  )}
                </div>
                <AppraisalForm
                  form={form}
                  setForm={setForm}
                  employeeEditable={ownEditable}
                  managerEditable={false}
                  managementEditable={false}
                  showManager={Boolean(appraisal?.released_to_employee)}
                />
                <div className="flex flex-wrap gap-2">
                  {ownEditable && (
                    <>
                      <button type="button" disabled={saving} onClick={() => saveMine(false)} className="inline-flex items-center gap-2 rounded-lg border border-line px-3 py-2 text-xs font-semibold">
                        <Save className="h-3.5 w-3.5" /> Save draft
                      </button>
                      <button type="button" disabled={saving} onClick={() => saveMine(true)} className="btn-gold inline-flex items-center gap-2">
                        <Send className="h-3.5 w-3.5" /> Submit
                      </button>
                    </>
                  )}
                  <button type="button" onClick={() => printAppraisal(mine.profile, appraisal)} className="inline-flex items-center gap-2 rounded-lg border border-line px-3 py-2 text-xs font-semibold">
                    <Printer className="h-3.5 w-3.5" /> Print / PDF
                  </button>
                </div>
              </>
            )}
          </div>
        )}

        {tab === 'team' && !review && (
          <div className="overflow-hidden rounded-xl border border-line bg-white shadow-card">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Employee</th>
                  <th className="px-4 py-3">Department</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Feedback</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody>
                {team.map((p) => (
                  <tr key={p.employee_profile_id} className="border-t border-line">
                    <td className="px-4 py-3">
                      <p className="font-semibold text-navy-900">{p.full_name}</p>
                      <p className="text-xs text-slate-500">{p.employee_id}</p>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{p.department || '—'}{p.is_active === false ? ' · Inactive' : ''}</td>
                    <td className="px-4 py-3">{STATUS_LABEL[p.status] || p.status}</td>
                    <td className="px-4 py-3">{p.released_to_employee ? 'Released' : 'Hidden'}</td>
                    <td className="px-4 py-3 text-right">
                      <button type="button" onClick={() => openReview(p)} className="text-xs font-semibold text-navy-900">Open</button>
                      {(canReview || canManage) && !p.released_to_employee && ['manager_reviewed', 'finalized'].includes(p.status) && (
                        <button type="button" onClick={() => releaseOne(p)} className="ml-3 text-xs font-semibold text-gold-600">Release</button>
                      )}
                    </td>
                  </tr>
                ))}
                {!team.length && (
                  <tr><td className="px-4 py-8 text-center text-sm text-slate-400" colSpan={5}>{canManage ? 'No employees in this universe.' : 'No reportees in this universe.'}</td></tr>
                )}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'team' && review && (
          <div className="space-y-4">
            <button type="button" onClick={() => setReview(null)} className="text-xs font-semibold text-navy-900">← Back to list</button>
            <div className="rounded-xl border border-line bg-white p-4 shadow-card">
              <p className="font-semibold text-navy-900">{review.profile.full_name}</p>
              <p className="text-xs text-slate-500">{review.profile.employee_id} · {STATUS_LABEL[review.appraisal.status]}</p>
            </div>
            <AppraisalForm
              form={activeForm}
              setForm={setActiveForm}
              employeeEditable={false}
              managerEditable={managerEditable}
              managementEditable={managementEditable}
              showManager
            />
            <div className="flex flex-wrap gap-2">
              {managerEditable && canReview && (
                <>
                  <button type="button" disabled={saving} onClick={() => saveReview(false)} className="rounded-lg border border-line px-3 py-2 text-xs font-semibold">Save review</button>
                  <button type="button" disabled={saving} onClick={() => saveReview(true)} className="btn-gold">Submit review</button>
                </>
              )}
              {managementEditable && (
                <button type="button" disabled={saving} onClick={finalizeReview} className="rounded-lg bg-navy-900 px-3 py-2 text-xs font-semibold text-white">Finalize</button>
              )}
              <button type="button" onClick={() => printAppraisal(review.profile, { ...review.appraisal, form: review.form })} className="inline-flex items-center gap-2 rounded-lg border border-line px-3 py-2 text-xs font-semibold">
                <Printer className="h-3.5 w-3.5" /> Print / PDF
              </button>
            </div>
          </div>
        )}

        {tab === 'admin' && canManage && monitor && (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {Object.entries(monitor.stats || {}).map(([k, v]) => (
                <div key={k} className="rounded-xl border border-line bg-white p-3 shadow-card">
                  <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">{k.replace('_', ' ')}</p>
                  <p className="mt-1 text-xl font-semibold text-navy-900">{v}</p>
                </div>
              ))}
            </div>
            <div className="rounded-xl border border-line bg-white p-4 shadow-card">
              <p className="mb-3 text-sm font-semibold text-navy-900">Appraisal window</p>
              <div className="grid gap-3 sm:grid-cols-3">
                <input className="input-base" type="date" value={windowForm.startDate} onChange={(e) => setWindowForm({ ...windowForm, startDate: e.target.value })} />
                <input className="input-base" type="date" value={windowForm.endDate} onChange={(e) => setWindowForm({ ...windowForm, endDate: e.target.value })} />
                <input className="input-base" value={windowForm.label} onChange={(e) => setWindowForm({ ...windowForm, label: e.target.value })} placeholder="Cycle label" />
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn-gold"
                  onClick={async () => {
                    try {
                      await annualAppraisalAPI.setWindow(windowForm);
                      toast('Appraisal window updated');
                      await loadMine();
                      await loadMonitor();
                    } catch (err) {
                      toast(err.message || 'Could not save window', 'error');
                    }
                  }}
                >
                  Save window
                </button>
                <button
                  type="button"
                  className="rounded-lg border border-line px-3 py-2 text-xs font-semibold"
                  onClick={async () => {
                    const ok = await confirmDialog({ title: 'Release all feedback?', message: 'Employees with a manager review or finalized form will see manager comments.', confirmLabel: 'Release all', tone: 'default' });
                    if (!ok) return;
                    try {
                      const res = await annualAppraisalAPI.releaseAll();
                      toast(`Released feedback for ${res.released} appraisals`);
                      await loadTeam();
                      await loadMonitor();
                    } catch (err) {
                      toast(err.message || 'Could not release feedback', 'error');
                    }
                  }}
                >
                  Release all feedback
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
      <Footer />
    </>
  );
}

function AppraisalForm({ form, setForm, employeeEditable, managerEditable, managementEditable, showManager }) {
  const setRating = (area, field, value) => {
    setForm({
      ...form,
      ratings: { ...form.ratings, [area]: { ...form.ratings[area], [field]: value } },
    });
  };
  const setList = (key, index, value) => {
    const next = [...(form[key] || ['', '', '', ''])];
    next[index] = value;
    setForm({ ...form, [key]: next });
  };

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-line bg-white p-4 shadow-card">
        <p className="text-xs font-bold uppercase tracking-wide text-gold-600">Rating scale</p>
        <div className="mt-2 grid gap-2 sm:grid-cols-5">
          {RATING_SCALE.map((r) => (
            <div key={r.scale} className="rounded-lg bg-slate-50 p-2 text-xs">
              <p className="font-semibold text-navy-900">{r.scale} {r.rating}</p>
              <p className="text-slate-500">{r.description}</p>
            </div>
          ))}
        </div>
      </div>

      {APPRAISAL_AREAS.map((area) => (
        <div key={area.key} className="rounded-xl border border-line bg-white p-4 shadow-card">
          <p className="font-semibold text-navy-900">{area.title}</p>
          <p className="mt-1 text-xs text-slate-500">{area.objective}</p>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-600">Employee rating</label>
              <RatingSelect value={form.ratings[area.key]?.employee_rating} disabled={!employeeEditable} onChange={(v) => setRating(area.key, 'employee_rating', v)} />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-600">Achievements</label>
              <textarea className="input-base w-full" rows={3} disabled={!employeeEditable} value={form.ratings[area.key]?.achievements || ''} onChange={(e) => setRating(area.key, 'achievements', e.target.value)} />
            </div>
            {showManager && (
              <>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">Manager rating</label>
                  <RatingSelect value={form.ratings[area.key]?.manager_rating} disabled={!managerEditable} onChange={(v) => setRating(area.key, 'manager_rating', v)} />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">Manager remarks</label>
                  <textarea className="input-base w-full" rows={3} disabled={!managerEditable} value={form.ratings[area.key]?.manager_remarks || ''} onChange={(e) => setRating(area.key, 'manager_remarks', e.target.value)} />
                </div>
              </>
            )}
          </div>
        </div>
      ))}

      <div className="rounded-xl border border-line bg-white p-4 shadow-card">
        <p className="font-semibold text-navy-900">Growth & goals</p>
        {[
          ['accomplishments_employee', 'Noteworthy accomplishments'],
          ['improvements_employee', 'Areas requiring improvement'],
          ['actions_employee', 'Actions taken to improve'],
          ['goals_employee', 'Development goals for next period'],
        ].map(([key, label]) => (
          <div key={key} className="mt-3">
            <p className="text-xs font-semibold text-slate-600">{label}</p>
            {[0, 1, 2, 3].map((i) => (
              <input key={i} className="input-base mt-1 w-full" disabled={!employeeEditable} value={form[key]?.[i] || ''} onChange={(e) => setList(key, i, e.target.value)} />
            ))}
          </div>
        ))}
        {showManager && (
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            {[['accomplishments_manager', 'Manager — accomplishments'], ['improvements_manager', 'Manager — improvements'], ['actions_manager', 'Manager — actions'], ['goals_manager', 'Manager — goals']].map(([key, label]) => (
              <div key={key}>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">{label}</label>
                <textarea className="input-base w-full" rows={3} disabled={!managerEditable} value={form[key] || ''} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-line bg-white p-4 shadow-card">
        <p className="font-semibold text-navy-900">Overall</p>
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          <RatingSelect value={form.employee_overall_rating} disabled={!employeeEditable} onChange={(v) => setForm({ ...form, employee_overall_rating: v })} />
          <textarea className="input-base w-full" rows={3} disabled={!employeeEditable} placeholder="Employee justification" value={form.employee_overall_justification || ''} onChange={(e) => setForm({ ...form, employee_overall_justification: e.target.value })} />
          {showManager && (
            <>
              <RatingSelect value={form.manager_overall_rating} disabled={!managerEditable} onChange={(v) => setForm({ ...form, manager_overall_rating: v })} />
              <textarea className="input-base w-full" rows={3} disabled={!managerEditable} placeholder="Manager overall remarks" value={form.manager_overall_remarks || ''} onChange={(e) => setForm({ ...form, manager_overall_remarks: e.target.value })} />
            </>
          )}
          {managementEditable || form.management_overall_rating ? (
            <>
              <RatingSelect value={form.management_overall_rating} disabled={!managementEditable} onChange={(v) => setForm({ ...form, management_overall_rating: v })} />
              <textarea className="input-base w-full" rows={3} disabled={!managementEditable} placeholder="Management remarks" value={form.management_overall_remarks || ''} onChange={(e) => setForm({ ...form, management_overall_remarks: e.target.value })} />
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
