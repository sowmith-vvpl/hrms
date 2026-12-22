import { useEffect, useState } from 'react';
import { Loader2 } from 'lucide-react';
import { Footer } from '../components/Footer';
import { lifecycleAPI } from '../services/api';

const STEP_LABEL = {
  waiting: 'Waiting for the joining date',
  add_to_directory: 'Joining date reached · add to the Employee Directory',
  directory: 'In the directory · start employee or intern probation',
  probation: 'Probation started',
  left: 'Left',
};

export function Communication() {
  const [items, setItems] = useState([]);
  const [state, setState] = useState('loading');
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    lifecycleAPI.joiners()
      .then((data) => {
        if (cancelled) return;
        setItems(Array.isArray(data?.items) ? data.items : []);
        setState('ready');
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err.message || 'Could not load onboarding');
        setState('error');
      });
    return () => { cancelled = true; };
  }, []);

  return (
    <>
      <div className="page-shell">
        <div className="animate-fade-up">
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">Communication & Onboarding</p>
          <h1 className="mt-1 font-display text-2xl font-semibold text-navy-900 md:text-3xl">Joining follow-up</h1>
          <p className="mt-1 text-sm text-slate-500">
            The same joiners as Recruitment and the Employee Directory. Each row shows the next step for that employee or intern.
          </p>
        </div>

        {state === 'loading' && (
          <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" /> Loading joiners…</p>
        )}
        {state === 'error' && <p className="text-sm font-semibold text-rose-700">{error}</p>}
        {state === 'ready' && items.length === 0 && (
          <p className="rounded-xl border border-dashed border-line bg-white px-4 py-8 text-center text-sm text-slate-500">
            No selected candidates or recent joiners in this universe.
          </p>
        )}
        {state === 'ready' && items.length > 0 && (
          <div className="card overflow-hidden">
            <table className="w-full text-left text-sm">
              <thead className="bg-canvas/70 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Person</th>
                  <th className="px-4 py-3">Department</th>
                  <th className="px-4 py-3">Joining</th>
                  <th className="px-4 py-3">Next step</th>
                </tr>
              </thead>
              <tbody>
                {items.map((person) => (
                  <tr key={person.key} className="border-t border-line">
                    <td className="px-4 py-3">
                      <p className="font-semibold text-navy-900">{person.full_name}</p>
                      <p className="text-xs text-slate-500">{person.designation || 'No designation'}{person.employee_id ? ` · ${person.employee_id}` : ''}</p>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{person.department || 'Not set'}</td>
                    <td className="px-4 py-3 text-slate-600">{person.joining_date || 'Not set'}</td>
                    <td className="px-4 py-3 font-semibold text-navy-900">
                      {person.staff_type ? `${person.staff_type} · ` : ''}
                      {STEP_LABEL[person.step] || person.step}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
      <Footer />
    </>
  );
}
