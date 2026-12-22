import { useEffect, useMemo, useState } from 'react';
import { Loader2 } from 'lucide-react';
import { Footer } from '../components/Footer';
import { confirmDialog, toast } from '../components/ui';
import { usePermission } from '../context/PermissionContext';
import { EMPLOYEE_SECTIONS, MANAGER_SECTIONS } from '../data/probationForm';
import { probationAPI } from '../services/api';

function Field({ field, value, disabled, onChange }) {
  if (field.type === 'rating10') {
    return (
      <select className="input-base w-full" disabled={disabled} value={value || '5'} onChange={(e) => onChange(e.target.value)}>
        {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => <option key={n} value={n}>{n}</option>)}
      </select>
    );
  }
  if (field.type === 'interest') {
    return (
      <select className="input-base w-full" disabled={disabled} value={value || 'Yes'} onChange={(e) => onChange(e.target.value)}>
        <option>Yes</option>
        <option>No</option>
        <option>Undecided</option>
      </select>
    );
  }
  if (field.type === 'supervision') {
    return (
      <select className="input-base w-full" disabled={disabled} value={value || 'Moderate'} onChange={(e) => onChange(e.target.value)}>
        <option>Constant</option>
        <option>Moderate</option>
        <option>Minimum</option>
      </select>
    );
  }
  return <textarea className="input-base w-full" rows={3} disabled={disabled} value={value || ''} onChange={(e) => onChange(e.target.value)} />;
}

function FormSections({ sections, values, disabled, onChange }) {
  return sections.map((section) => (
    <div key={section.id} className="rounded-xl border border-line bg-white p-4 shadow-card">
      <p className="text-[11px] font-bold uppercase tracking-wide text-gold-600">Section {section.id}</p>
      <h3 className="font-semibold text-navy-900">{section.title}</h3>
      <div className="mt-3 space-y-3">
        {section.fields.map((field) => (
          <div key={field.key}>
            <label className="mb-1 block text-xs font-semibold text-slate-600">{field.label}</label>
            <Field field={field} value={values?.[field.key]} disabled={disabled} onChange={(v) => onChange(field.key, v)} />
          </div>
        ))}
      </div>
    </div>
  ));
}

export function Probation() {
  const { hasPermission } = usePermission();
  const canFill = hasPermission('probation', 'fill');
  const canReview = hasPermission('probation', 'review');
  const canManage = hasPermission('probation', 'manage');
  const tabs = useMemo(() => {
    const list = [{ id: 'mine', label: 'My Probation' }];
    if (canReview || canManage) list.push({ id: 'reviews', label: 'Reviews' });
    if (canManage) list.push({ id: 'register', label: 'Register' });
    return list;
  }, [canReview, canManage]);

  const [tab, setTab] = useState('mine');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [mine, setMine] = useState(null);
  const [answers, setAnswers] = useState({});
  const [reviews, setReviews] = useState([]);
  const [review, setReview] = useState(null);
  const [dash, setDash] = useState(null);
  const [directory, setDirectory] = useState([]);
  const [form, setForm] = useState({
    employee_profile_id: '',
    staff_type: 'Employee',
    joining_date: '',
    probation_start_date: '',
    probation_duration_days: 30,
  });

  const reload = async () => {
    const tasks = [probationAPI.me()];
    if (canReview || canManage) tasks.push(probationAPI.reviews());
    if (canManage) tasks.push(probationAPI.dashboard(), probationAPI.directory());
    const results = await Promise.all(tasks);
    const me = results[0];
    setMine(me);
    setAnswers(me?.appraisal?.employee_answers || {});
    let next = 1;
    if (canReview || canManage) {
      setReviews(results[next].people || []);
      next += 1;
    }
    if (canManage) {
      setDash(results[next]);
      setDirectory(results[next + 1].people || []);
    }
  };

  useEffect(() => {
    (async () => {
      setLoading(true);
      try {
        await reload();
      } catch (err) {
        toast(err.message || 'Could not load probation', 'error');
      } finally {
        setLoading(false);
      }
    })();
  }, [canReview, canManage]);

  const ownEditable = Boolean(canFill && mine?.appraisal && mine.appraisal.status === 'draft' && mine.record?.is_active);

  const saveMine = async (submit) => {
    if (submit) {
      const ok = await confirmDialog({ title: 'Submit probation form?', message: 'After submit the form is locked.', confirmLabel: 'Submit', tone: 'default' });
      if (!ok) return;
    }
    setSaving(true);
    try {
      await probationAPI.saveMe(answers, submit);
      toast(submit ? 'Probation form submitted' : 'Draft saved');
      await reload();
    } catch (err) {
      toast(err.message || 'Could not save form', 'error');
    } finally {
      setSaving(false);
    }
  };

  const openReview = async (person) => {
    try {
      const data = await probationAPI.review(person.id);
      setReview(data);
      setTab('reviews');
    } catch (err) {
      toast(err.message || 'Could not open review', 'error');
    }
  };

  const saveReview = async (submit) => {
    if (!review) return;
    setSaving(true);
    try {
      await probationAPI.saveReview(review.record.id, review.appraisal.manager_feedback, submit);
      toast(submit ? 'Probation review finalized' : 'Review saved');
      setReview(await probationAPI.review(review.record.id));
      await reload();
    } catch (err) {
      toast(err.message || 'Could not save review', 'error');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center text-slate-500">
        <Loader2 className="mr-2 h-5 w-5 animate-spin" /> Loading probation…
      </div>
    );
  }

  return (
    <>
      <div className="page-shell">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">People</p>
          <h1 className="mt-1 font-display text-2xl font-semibold text-navy-900 md:text-3xl">Probation & Onboarding</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            HR registers people already in Employee Directory. Employees fill the probation form with their existing HRMS login.
          </p>
        </div>

        <div className="flex gap-1 overflow-x-auto rounded-xl border border-line bg-white p-1 shadow-card">
          {tabs.map((t) => (
            <button key={t.id} type="button" onClick={() => { setTab(t.id); if (t.id !== 'reviews') setReview(null); }} className={`rounded-lg px-3 py-2 text-xs font-semibold ${tab === t.id ? 'bg-navy-900 text-white' : 'text-slate-500'}`}>
              {t.label}
            </button>
          ))}
        </div>

        {tab === 'mine' && (
          <div className="space-y-4">
            {!mine?.record ? (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
                {mine?.reason === 'no_employee_id' && 'Your login has no Employee ID. Ask HR to set it on your staff account.'}
                {mine?.reason === 'no_directory_record' && 'No Employee Directory record matches your Employee ID.'}
                {mine?.reason === 'other_universe' && 'Your employee record is in the other business unit. Switch Ops / Tech, or ask HR.'}
                {(mine?.reason === 'not_on_register' || !mine?.reason) && 'You are not on the probation register. HR can add you from Register if you are in the Employee Directory.'}
              </div>
            ) : (
              <>
                <div className="rounded-xl border border-line bg-white p-4 shadow-card">
                  <p className="font-semibold text-navy-900">{mine.record.full_name}</p>
                  <p className="text-xs text-slate-500">
                    {mine.record.employee_id} · {mine.record.staff_type} · ends {mine.record.probation_end_date || '—'}
                    {mine.record.days_remaining != null ? ` · ${mine.record.days_remaining} days left` : ''}
                  </p>
                  <p className="mt-1 text-xs font-semibold">Status: {mine.appraisal?.status}</p>
                </div>
                <FormSections sections={EMPLOYEE_SECTIONS} values={answers} disabled={!ownEditable} onChange={(k, v) => setAnswers({ ...answers, [k]: v })} />
                {ownEditable && (
                  <div className="flex gap-2">
                    <button type="button" disabled={saving} onClick={() => saveMine(false)} className="rounded-lg border border-line px-3 py-2 text-xs font-semibold">Save draft</button>
                    <button type="button" disabled={saving} onClick={() => saveMine(true)} className="btn-gold">Submit</button>
                  </div>
                )}
                {mine.appraisal?.status === 'finalized' && (
                  <FormSections sections={MANAGER_SECTIONS} values={mine.appraisal.manager_feedback} disabled onChange={() => {}} />
                )}
              </>
            )}
          </div>
        )}

        {tab === 'reviews' && !review && (
          <div className="overflow-hidden rounded-xl border border-line bg-white shadow-card">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr><th className="px-4 py-3">Person</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Status</th><th className="px-4 py-3" /></tr>
              </thead>
              <tbody>
                {reviews.map((p) => (
                  <tr key={p.id} className="border-t border-line">
                    <td className="px-4 py-3"><p className="font-semibold">{p.full_name}</p><p className="text-xs text-slate-500">{p.employee_id}</p></td>
                    <td className="px-4 py-3">{p.staff_type}</td>
                    <td className="px-4 py-3">{p.appraisal_status}</td>
                    <td className="px-4 py-3 text-right"><button type="button" className="text-xs font-semibold" onClick={() => openReview(p)}>Open</button></td>
                  </tr>
                ))}
                {!reviews.length && <tr><td className="px-4 py-8 text-center text-slate-400" colSpan={4}>No probation reviews waiting.</td></tr>}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'reviews' && review && (
          <div className="space-y-4">
            <button type="button" onClick={() => setReview(null)} className="text-xs font-semibold">← Back</button>
            <div className="rounded-xl border border-line bg-white p-4 shadow-card">
              <p className="font-semibold">{review.record.full_name}</p>
              <p className="text-xs text-slate-500">{review.record.staff_type} · {review.appraisal.status}</p>
            </div>
            <FormSections sections={EMPLOYEE_SECTIONS} values={review.appraisal.employee_answers} disabled onChange={() => {}} />
            <FormSections
              sections={MANAGER_SECTIONS}
              values={review.appraisal.manager_feedback}
              disabled={
                review.appraisal.status === 'finalized'
                || !(canManage || (canReview && review.appraisal.status === 'submitted'))
              }
              onChange={(k, v) => setReview({ ...review, appraisal: { ...review.appraisal, manager_feedback: { ...review.appraisal.manager_feedback, [k]: v } } })}
            />
            {review.appraisal.status !== 'finalized' && (canManage || (canReview && review.appraisal.status === 'submitted')) && (
              <div className="flex gap-2">
                <button type="button" disabled={saving} onClick={() => saveReview(false)} className="rounded-lg border border-line px-3 py-2 text-xs font-semibold">Save review</button>
                <button type="button" disabled={saving} onClick={() => saveReview(true)} className="btn-gold">Finalize review</button>
              </div>
            )}
          </div>
        )}

        {tab === 'register' && canManage && (
          <div className="space-y-4">
            {dash?.stats && (
              <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
                {Object.entries(dash.stats).map(([k, v]) => (
                  <div key={k} className="rounded-xl border border-line bg-white p-3 shadow-card">
                    <p className="text-[10px] font-bold uppercase text-slate-400">{k.replace('_', ' ')}</p>
                    <p className="text-xl font-semibold text-navy-900">{v}</p>
                  </div>
                ))}
              </div>
            )}
            <div className="rounded-xl border border-line bg-white p-4 shadow-card">
              <p className="mb-3 text-sm font-semibold">Add from Employee Directory</p>
              <div className="grid gap-3 md:grid-cols-2">
                <select className="input-base" value={form.employee_profile_id} onChange={(e) => {
                  const person = directory.find((p) => String(p.id) === e.target.value);
                  setForm({
                    ...form,
                    employee_profile_id: e.target.value,
                    joining_date: person?.date_of_joining || '',
                    probation_start_date: person?.date_of_joining || '',
                  });
                }}>
                  <option value="">Select employee</option>
                  {directory.filter((p) => !p.already_onboarded).map((p) => (
                    <option key={p.id} value={p.id}>{p.full_name} · {p.employee_id}</option>
                  ))}
                </select>
                <select className="input-base" value={form.staff_type} onChange={(e) => setForm({ ...form, staff_type: e.target.value })}>
                  <option>Employee</option>
                  <option>Intern</option>
                </select>
                <input className="input-base" type="date" value={form.joining_date} onChange={(e) => setForm({ ...form, joining_date: e.target.value })} />
                <input className="input-base" type="date" value={form.probation_start_date} onChange={(e) => setForm({ ...form, probation_start_date: e.target.value })} />
                <select className="input-base" value={form.probation_duration_days} onChange={(e) => setForm({ ...form, probation_duration_days: Number(e.target.value) })}>
                  {[15, 30, 60, 75, 90].map((d) => <option key={d} value={d}>{d} days</option>)}
                </select>
              </div>
              <button
                type="button"
                className="btn-gold mt-3"
                onClick={async () => {
                  if (!form.employee_profile_id) return toast('Select an employee', 'error');
                  try {
                    await probationAPI.onboard({ ...form, employee_profile_id: Number(form.employee_profile_id) });
                    toast('Added to probation register');
                    setForm({ employee_profile_id: '', staff_type: 'Employee', joining_date: '', probation_start_date: '', probation_duration_days: 30 });
                    await reload();
                  } catch (err) {
                    toast(err.message || 'Could not onboard', 'error');
                  }
                }}
              >
                Add to register
              </button>
            </div>
            <div className="overflow-hidden rounded-xl border border-line bg-white shadow-card">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr><th className="px-4 py-3">Person</th><th className="px-4 py-3">End</th><th className="px-4 py-3">Days left</th><th className="px-4 py-3">Active</th></tr>
                </thead>
                <tbody>
                  {(dash?.people || []).map((p) => (
                    <tr key={p.id} className="border-t border-line">
                      <td className="px-4 py-3"><p className="font-semibold">{p.full_name}</p><p className="text-xs text-slate-500">{p.employee_id} · {p.staff_type}</p></td>
                      <td className="px-4 py-3">{p.probation_end_date || '—'}</td>
                      <td className="px-4 py-3">{p.days_remaining ?? '—'}</td>
                      <td className="px-4 py-3">
                        <button
                          type="button"
                          className="text-xs font-semibold"
                          onClick={async () => {
                            try {
                              await probationAPI.update(p.id, { is_active: !p.is_active });
                              toast(p.is_active ? 'Marked inactive' : 'Reactivated');
                              await reload();
                            } catch (err) {
                              toast(err.message || 'Could not update', 'error');
                            }
                          }}
                        >
                          {p.is_active ? 'Deactivate' : 'Reactivate'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
      <Footer />
    </>
  );
}
