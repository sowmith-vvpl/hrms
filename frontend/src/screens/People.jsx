import { useEffect, useState } from 'react';
import { Contact, UserCheck, Loader2 } from 'lucide-react';
import { Footer } from '../components/Footer';
import { usePermission } from '../context/PermissionContext';
import { lifecycleAPI } from '../services/api';
import { EmployeeDirectory } from './directory/EmployeeDirectory';

const STEP_LABEL = {
  waiting: 'Selected · joining date not reached',
  add_to_directory: 'Joined · add to the directory',
  directory: 'In the directory · start probation',
  probation: 'On probation',
  left: 'Left',
};

export function Directory({ prefill = null, onPrefillUsed, openEmployeeId = null, onOpenedEmployee }) {
  const [activeTab, setActiveTab] = useState('team');
  const [joiners, setJoiners] = useState([]);
  const [state, setState] = useState('idle');
  const [error, setError] = useState('');
  const [localPrefill, setLocalPrefill] = useState(null);
  const { canCreate } = usePermission();
  const activePrefill = localPrefill || prefill;

  useEffect(() => {
    if (activePrefill || openEmployeeId) setActiveTab('team');
  }, [activePrefill, openEmployeeId]);

  useEffect(() => {
    if (activeTab !== 'onboarding') return undefined;
    let cancelled = false;
    setState('loading');
    lifecycleAPI.joiners()
      .then((data) => {
        if (cancelled) return;
        setJoiners(Array.isArray(data?.items) ? data.items : []);
        setError('');
        setState('ready');
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err.message || 'Could not load joiners');
        setState('error');
      });
    return () => { cancelled = true; };
  }, [activeTab]);

  return (
    <>
      <div className="page-shell">
        <div className="animate-fade-up">
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">Employee Lifecycle</p>
          <h1 className="mt-1 font-display text-xl font-semibold text-navy-900 sm:text-2xl md:text-3xl">Directory & Onboarding</h1>
          <p className="mt-1 text-sm text-slate-500">
            {activeTab === 'team'
              ? 'Everyone who works here — open a person to see their company details first, then personal details.'
              : 'Selected candidates and recent joiners, from the joining date through directory and probation.'}
          </p>
        </div>

        <div className="flex animate-fade-up flex-col gap-3 md:flex-row md:items-center" style={{ animationDelay: '60ms' }}>
          <div className="flex gap-1 overflow-x-auto rounded-xl border border-line bg-white p-1 shadow-card">
            {([['team', Contact, 'Employee Directory', 'Directory'], ['onboarding', UserCheck, 'Onboarding Tracker', 'Onboarding']]).map(([v, Icon, label, short]) => (
              <button
                key={v}
                onClick={() => setActiveTab(v)}
                className={`flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition-all sm:px-3.5 ${
                  activeTab === v ? 'bg-navy-900 text-white shadow-card' : 'text-slate-500 hover:text-navy-900'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span className="sm:hidden">{short}</span>
                <span className="hidden sm:inline">{label}</span>
              </button>
            ))}
          </div>
        </div>

        {activeTab === 'team' ? (
          <EmployeeDirectory
            prefill={activePrefill}
            onPrefillUsed={() => {
              setLocalPrefill(null);
              onPrefillUsed?.();
            }}
            openEmployeeId={openEmployeeId}
            onOpenedEmployee={onOpenedEmployee}
          />
        ) : (
          <div className="animate-fade-up space-y-3" style={{ animationDelay: '100ms' }}>
            {state === 'loading' && (
              <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" /> Loading joiners…</p>
            )}
            {state === 'error' && <p className="text-sm font-semibold text-rose-700">{error}</p>}
            {state === 'ready' && joiners.length === 0 && (
              <p className="rounded-xl border border-dashed border-line bg-white px-4 py-8 text-center text-sm text-slate-500">
                No selected candidates or recent joiners in this universe.
              </p>
            )}
            {joiners.map((person) => (
              <div key={person.key} className="card p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="text-sm font-bold text-navy-900">{person.full_name}</p>
                    <p className="text-xs text-slate-500">
                      {person.designation || 'No designation'} · {person.department || 'Department not set'}
                      {person.employee_id ? ` · ${person.employee_id}` : ''}
                    </p>
                  </div>
                  <span className="badge bg-navy-900/5 text-navy-900">
                    {person.joining_date ? `Joins ${person.joining_date}` : 'Joining date not set'}
                  </span>
                </div>
                <p className="mt-3 text-xs font-semibold text-navy-800">
                  {person.staff_type ? `${person.staff_type} · ` : ''}
                  {STEP_LABEL[person.step] || person.step}
                  {person.probation_end_date ? ` · ends ${person.probation_end_date}` : ''}
                  {` · ${person.assets_assigned || 0} asset${person.assets_assigned === 1 ? '' : 's'}`}
                </p>
                {person.step === 'add_to_directory' && canCreate('employees') && (
                  <button
                    type="button"
                    className="btn-gold mt-3"
                    onClick={() => {
                      setLocalPrefill({
                        full_name: person.full_name || '',
                        department: person.department || '',
                        designation: person.designation || '',
                        date_of_joining: person.joining_date || '',
                        contact_number: person.contact_number || '',
                        languages: person.languages || [],
                      });
                      setActiveTab('team');
                    }}
                  >
                    Add to Employee Directory
                  </button>
                )}
                {person.step === 'directory' && (
                  <p className="mt-2 text-[11px] text-slate-500">Onboard this person from Probation & Onboarding as an employee or intern.</p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
      <Footer />
    </>
  );
}
