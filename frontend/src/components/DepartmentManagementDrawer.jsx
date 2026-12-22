import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Building2,
  Plus,
  Search,
  Edit2,
  Trash2,
  Lock,
  Unlock,
  X,
  Loader,
  AlertCircle,
} from 'lucide-react';
import { toast } from './ui';
import { departmentAPI } from '../services/api';
import { useBusinessUnit } from '../context/BusinessUnitContext';
import {
  BOTH,
  BUSINESS_UNIT_LABELS,
  DEPARTMENT_UNITS,
  OPERATIONS,
  normalizeDepartmentUnit,
} from '../data/businessUnit';

const EMPTY_FORM = {
  department_name: '',
  department_code: '',
  description: '',
  business_unit: OPERATIONS,
  lead_profile_id: '',
  reports_to_id: '',
};

/** The people in one department, from both the Employee Directory and the organization tree. */
function DepartmentPeople({ dept }) {
  const [open, setOpen] = useState(false);
  const [state, setState] = useState('idle'); // idle | loading | ready | error
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  const toggle = async () => {
    const next = !open;
    setOpen(next);
    if (!next) return;
    setState('loading');
    setError('');
    try {
      setData(await departmentAPI.getPeople(dept.department_id));
      setState('ready');
    } catch (err) {
      setError(err.message || 'Could not load the people');
      setState('error');
    }
  };

  const directory = data?.directory;
  const treeOnly = (data?.tree || []).filter((p) => !p.in_directory);
  return (
    <div className="mt-2">
      <button type="button" onClick={toggle} className="text-[11px] font-semibold text-blue-600 hover:underline">
        {open ? 'Hide people' : 'View people'}
      </button>
      {open && (
        <div className="mt-2 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
          {state === 'loading' && <p>Loading…</p>}
          {state === 'error' && <p className="text-rose-600">{error}</p>}
          {state === 'ready' && (
            <>
              {directory && (
                <div>
                  <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Employee Directory ({directory.length})</p>
                  {directory.length === 0 && <p className="mt-1 text-slate-400">No one yet.</p>}
                  <ul className="mt-1 space-y-1">
                    {directory.map((p) => (
                      <li key={p.id} className="flex flex-wrap items-center gap-x-2">
                        <span className={`font-semibold ${p.is_active ? 'text-navy-900' : 'text-slate-400 line-through'}`}>{p.full_name}</span>
                        <span className="text-slate-400">{p.employee_id}{p.designation ? ` · ${p.designation}` : ''}</span>
                        {!p.is_active && <span className="text-rose-600">left</span>}
                        {p.is_active && (
                          <span className={p.on_tree ? 'text-emerald-700' : 'text-slate-400'}>
                            {p.on_tree ? 'on org tree' : 'not on org tree'}
                          </span>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {data?.tree && treeOnly.length > 0 && (
                <div className="mt-3">
                  <p className="text-[10px] font-bold uppercase tracking-wider text-amber-700">On the tree but not in the directory ({treeOnly.length})</p>
                  <ul className="mt-1 space-y-1">
                    {treeOnly.map((p) => (
                      <li key={p.id}><span className="font-semibold text-navy-900">{p.name}</span> <span className="text-slate-400">· {p.title}</span></li>
                    ))}
                  </ul>
                </div>
              )}
              {!directory && !data?.tree && <p className="text-slate-400">You do not have access to see the people.</p>}
            </>
          )}
        </div>
      )}
    </div>
  );
}

export function DepartmentManagementDrawer({
  open,
  onClose,
  departments,
  loading,
  fetchDepartments,
  createDepartment,
  updateDepartment,
  deactivateDepartment,
  reactivateDepartment,
  deleteDepartment,
}) {
  const { active: activeUnit, label: unitLabel } = useBusinessUnit();
  const [searchQuery, setSearchQuery] = useState('');
  const [includeInactive, setIncludeInactive] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [editingDept, setEditingDept] = useState(null);
  const [deptForm, setDeptForm] = useState(EMPTY_FORM);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [orgOptions, setOrgOptions] = useState({ reports_to: [], leads: [] });
  const busyRef = useRef(false);

  useEffect(() => {
    if (!open) return;
    fetchDepartments(includeInactive);
  }, [open, includeInactive, fetchDepartments, activeUnit]);

  useEffect(() => {
    if (!open) {
      setSearchQuery('');
      setShowForm(false);
      setEditingDept(null);
      setDeptForm(EMPTY_FORM);
      setDeleteTarget(null);
      busyRef.current = false;
      setSaving(false);
    }
  }, [open]);

  const filteredDepartments = useMemo(() => {
    const list = Array.isArray(departments) ? departments : [];
    if (!searchQuery.trim()) return list;
    const q = searchQuery.toLowerCase();
    return list.filter(
      (d) =>
        d.department_name?.toLowerCase().includes(q) ||
        d.department_code?.toLowerCase().includes(q) ||
        d.description?.toLowerCase().includes(q)
    );
  }, [departments, searchQuery]);

  const runExclusive = async (fn) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setSaving(true);
    try {
      await fn();
    } finally {
      busyRef.current = false;
      setSaving(false);
    }
  };

  const loadOrgOptions = () => {
    departmentAPI.getOrgOptions().then(setOrgOptions).catch(() => {});
  };

  const openCreateForm = () => {
    loadOrgOptions();
    setEditingDept(null);
    setDeptForm({ ...EMPTY_FORM, business_unit: activeUnit || OPERATIONS });
    setShowForm(true);
  };

  const openEditForm = (dept) => {
    loadOrgOptions();
    setEditingDept(dept);
    setDeptForm({
      department_name: dept.department_name || '',
      department_code: dept.department_code || '',
      description: dept.description || '',
      business_unit: normalizeDepartmentUnit(dept.business_unit) || OPERATIONS,
      lead_profile_id: dept.lead_profile_id || '',
      reports_to_id: dept.reports_to_id || '',
    });
    setShowForm(true);
  };

  const closeForm = () => {
    setShowForm(false);
    setEditingDept(null);
    setDeptForm({ ...EMPTY_FORM, business_unit: activeUnit || OPERATIONS });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!deptForm.department_name.trim()) {
      toast('Department name is required', 'error');
      return;
    }

    if (!editingDept && (!deptForm.lead_profile_id || !deptForm.reports_to_id)) {
      toast('Choose the team lead and who they report to', 'error');
      return;
    }

    await runExclusive(async () => {
      const payload = {
        ...(deptForm.lead_profile_id ? { lead_profile_id: Number(deptForm.lead_profile_id) } : {}),
        ...(deptForm.reports_to_id ? { reports_to_id: deptForm.reports_to_id } : {}),
        department_name: deptForm.department_name.trim(),
        department_code: deptForm.department_code.trim() || null,
        description: deptForm.description.trim() || null,
        business_unit: normalizeDepartmentUnit(deptForm.business_unit) || OPERATIONS,
      };

      const result = editingDept
        ? await updateDepartment(editingDept.department_id, payload)
        : await createDepartment(payload);

      if (result.success) {
        toast(
          result.message ||
            (editingDept ? 'Department updated successfully' : 'Department created successfully'),
          'success'
        );
        closeForm();
        await fetchDepartments(includeInactive);
      } else {
        toast(result.error || 'Failed to save department', 'error');
      }
    });
  };

  const handleToggleActive = async (dept) => {
    await runExclusive(async () => {
      const result = dept.is_active
        ? await deactivateDepartment(dept.department_id)
        : await reactivateDepartment(dept.department_id);

      if (result.success) {
        toast(
          result.message || (dept.is_active ? 'Department deactivated' : 'Department reactivated'),
          'success'
        );
        await fetchDepartments(includeInactive);
      } else {
        toast(result.error || 'Failed to update department status', 'error');
      }
    });
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    const target = deleteTarget;

    await runExclusive(async () => {
      const result = await deleteDepartment(target.department_id);
      if (result.success) {
        toast(result.message || 'Department deleted successfully', 'success');
        setDeleteTarget(null);
        await fetchDepartments(includeInactive);
      } else {
        toast(result.error || 'Failed to delete department', 'error');
      }
    });
  };

  if (!open) return null;

  return (
    <>
      <div className="fixed inset-0 z-50 flex">
        <div className="absolute inset-0 bg-black/50" onClick={onClose} />
        <div className="relative ml-auto flex h-full w-full max-w-lg flex-col bg-white shadow-2xl sm:rounded-l-2xl">
          <div className="relative border-b border-line p-4 sm:p-5">
            <button
              onClick={onClose}
              className="absolute right-4 top-4 rounded-lg p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-700"
              aria-label="Close departments"
            >
              <X className="h-5 w-5" />
            </button>
            <div className="flex items-start gap-3 pr-8">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-navy-900 text-gold-400">
                <Building2 className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <h2 className="text-lg font-semibold text-navy-900">Departments</h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  {unitLabel || 'Operations'} universe — only these departments appear in hiring and the directory for this side.
                </p>
              </div>
            </div>
          </div>

          <div className="space-y-3 border-b border-line p-4 sm:p-5">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search departments..."
                className="input-base w-full pl-9"
              />
            </div>

            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-600">
                <input
                  type="checkbox"
                  checked={includeInactive}
                  onChange={(e) => setIncludeInactive(e.target.checked)}
                  className="rounded border-line"
                />
                Show inactive
              </label>
              <button
                onClick={openCreateForm}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-gold-500 px-3 py-2 text-xs font-semibold text-white transition-all hover:bg-gold-600 sm:w-auto"
              >
                <Plus className="h-4 w-4" />
                New Department
              </button>
            </div>
          </div>

          {showForm && (
            <div className="border-b border-line bg-canvas/70 p-4 sm:p-5">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-navy-900">
                  {editingDept ? 'Edit Department' : 'Create Department'}
                </h3>
                <button
                  onClick={closeForm}
                  className="rounded-lg p-1 text-slate-400 hover:bg-white hover:text-slate-700"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <form onSubmit={handleSubmit} className="space-y-3">
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                    Department Name *
                  </label>
                  <input
                    type="text"
                    value={deptForm.department_name}
                    onChange={(e) =>
                      setDeptForm({ ...deptForm, department_name: e.target.value })
                    }
                    placeholder="e.g., Human Resources"
                    className="input-base w-full"
                    required
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">Code</label>
                  <input
                    type="text"
                    value={deptForm.department_code}
                    onChange={(e) =>
                      setDeptForm({ ...deptForm, department_code: e.target.value })
                    }
                    placeholder="e.g., HR"
                    className="input-base w-full"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                    Description
                  </label>
                  <textarea
                    rows={2}
                    value={deptForm.description}
                    onChange={(e) =>
                      setDeptForm({ ...deptForm, description: e.target.value })
                    }
                    placeholder="Optional description"
                    className="input-base w-full resize-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">Team lead *</label>
                  <select
                    className="input-base w-full"
                    value={deptForm.lead_profile_id}
                    onChange={(e) => setDeptForm({ ...deptForm, lead_profile_id: e.target.value })}
                    required={!editingDept}
                  >
                    <option value="">Select from the Employee Directory…</option>
                    {orgOptions.leads.map((p) => (
                      <option key={p.profile_id} value={p.profile_id}>
                        {p.name} · {p.employee_id}{p.designation ? ` · ${p.designation}` : ''}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">Team lead reports to *</label>
                  <select
                    className="input-base w-full"
                    value={deptForm.reports_to_id}
                    onChange={(e) => setDeptForm({ ...deptForm, reports_to_id: e.target.value })}
                    required={!editingDept}
                  >
                    <option value="">CEO or executive…</option>
                    {orgOptions.reports_to.map((b) => (
                      <option key={b.id} value={b.id}>{b.name} · {b.title}</option>
                    ))}
                  </select>
                  <p className="mt-1 text-[10px] text-slate-400">
                    Under the COO is Operations, everyone else is Tech. The team lead, the team and everyone in this department
                    appear on the organization tree by themselves.
                  </p>
                </div>
                <div className="flex flex-col-reverse gap-2 sm:flex-row">
                  <button
                    type="button"
                    onClick={closeForm}
                    className="flex-1 rounded-lg border border-line px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-white"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={saving}
                    className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg bg-navy-900 px-3 py-2 text-xs font-semibold text-white hover:bg-navy-800 disabled:opacity-50"
                  >
                    {saving ? <Loader className="h-3.5 w-3.5 animate-spin" /> : null}
                    {editingDept ? 'Update' : 'Create'}
                  </button>
                </div>
              </form>
            </div>
          )}

          <div className="flex-1 overflow-y-auto p-4 safe-pb sm:p-5">
            {loading && !filteredDepartments.length ? (
              <div className="flex h-40 flex-col items-center justify-center gap-2 text-slate-500">
                <Loader className="h-6 w-6 animate-spin text-gold-500" />
                <p className="text-sm">Loading departments...</p>
              </div>
            ) : filteredDepartments.length === 0 ? (
              <div className="rounded-xl border border-dashed border-line bg-slate-50 px-4 py-10 text-center">
                <Building2 className="mx-auto mb-3 h-10 w-10 text-slate-300" />
                <p className="text-sm font-medium text-slate-600">No departments found</p>
                <p className="mt-1 text-xs text-slate-500">
                  {searchQuery
                    ? 'Try a different search.'
                    : 'Create the first department to get started.'}
                </p>
                {!searchQuery && (
                  <button
                    onClick={openCreateForm}
                    className="mt-4 inline-flex items-center gap-2 rounded-lg bg-gold-500 px-3 py-2 text-xs font-semibold text-white hover:bg-gold-600"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    New Department
                  </button>
                )}
              </div>
            ) : (
              <div className="space-y-3">
                {filteredDepartments.map((dept) => (
                  <div
                    key={dept.department_id}
                    className="rounded-xl border border-line bg-white p-3.5 shadow-card"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="truncate text-sm font-bold text-navy-900">
                            {dept.department_name}
                          </p>
                          {dept.department_code ? (
                            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600">
                              {dept.department_code}
                            </span>
                          ) : null}
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              dept.is_active
                                ? 'bg-emerald-50 text-emerald-700'
                                : 'bg-slate-100 text-slate-600'
                            }`}
                          >
                            {dept.is_active ? 'Active' : 'Inactive'}
                          </span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              dept.business_unit === BOTH
                                ? 'bg-gold-500/15 text-navy-900'
                                : 'bg-navy-900/5 text-navy-900'
                            }`}
                          >
                            {BUSINESS_UNIT_LABELS[normalizeDepartmentUnit(dept.business_unit) || OPERATIONS]}
                          </span>
                        </div>
                        {!dept.lead ? (
                          <p className="mt-1 text-[11px] text-slate-500">
                            The team lead is picked automatically when the first person joins this department.
                          </p>
                        ) : (
                          <p className="mt-1 text-[11px] text-slate-500">
                            Team lead <span className="font-semibold text-navy-900">{dept.lead?.name}</span>
                            {' · reports to '}
                            <span className="font-semibold text-navy-900">{dept.reports_to?.name}</span>
                            {dept.reports_to?.title ? ` (${dept.reports_to.title})` : ''}
                          </p>
                        )}
                        {dept.description ? (
                          <p className="mt-1 line-clamp-2 text-xs text-slate-500">
                            {dept.description}
                          </p>
                        ) : null}
                        {dept.usage?.total > 0 ? (
                          <p className="mt-1 text-[11px] text-slate-500">
                            {[
                              dept.usage.org_tree ? `Org tree ${dept.usage.org_tree}` : null,
                              dept.usage.directory ? `Directory ${dept.usage.directory}` : null,
                              dept.usage.teams ? `Teams ${dept.usage.teams}` : null,
                              dept.usage.staff ? `Staff ${dept.usage.staff}` : null,
                              dept.usage.candidates ? `Candidates ${dept.usage.candidates}` : null,
                            ].filter(Boolean).join(' · ')}
                          </p>
                        ) : null}
                      </div>
                    </div>

                    <DepartmentPeople dept={dept} />

                    <div className="mt-3 flex flex-wrap gap-2">
                      <button
                        onClick={() => openEditForm(dept)}
                        disabled={saving}
                        className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-blue-200 px-3 py-2 text-[11px] font-medium text-blue-600 hover:bg-blue-50 disabled:opacity-50 sm:flex-none"
                      >
                        <Edit2 className="h-3.5 w-3.5" />
                        Edit
                      </button>
                      <button
                        onClick={() => handleToggleActive(dept)}
                        disabled={saving}
                        className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-amber-200 px-3 py-2 text-[11px] font-medium text-amber-700 hover:bg-amber-50 disabled:opacity-50 sm:flex-none"
                      >
                        {dept.is_active ? (
                          <Lock className="h-3.5 w-3.5" />
                        ) : (
                          <Unlock className="h-3.5 w-3.5" />
                        )}
                        {dept.is_active ? 'Deactivate' : 'Reactivate'}
                      </button>
                      <button
                        onClick={() => setDeleteTarget(dept)}
                        disabled={saving}
                        className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-rose-200 px-3 py-2 text-[11px] font-medium text-rose-600 hover:bg-rose-50 disabled:opacity-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Delete
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {deleteTarget && (
        <div className="modal-scrim z-[60]">
          <div className="modal-panel animate-scale-in sm:max-w-sm">
            <div className="mb-3 flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-rose-50 text-rose-600">
                <AlertCircle className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <h3 className="text-base font-semibold text-navy-900">Delete department?</h3>
                <p className="mt-1 text-sm text-slate-600">
                  Permanently delete <strong>{deleteTarget.department_name}</strong>? This cannot be
                  undone.
                </p>
              </div>
            </div>
            <div className="flex flex-col-reverse gap-2 sm:flex-row">
              <button
                onClick={() => setDeleteTarget(null)}
                disabled={saving}
                className="flex-1 rounded-lg border border-line px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={confirmDelete}
                disabled={saving}
                className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg bg-rose-500 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-600 disabled:opacity-50"
              >
                {saving ? <Loader className="h-4 w-4 animate-spin" /> : null}
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
