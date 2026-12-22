import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  Filter,
  History,
  Loader,
  RefreshCw,
  Search,
  XCircle,
} from 'lucide-react';
import { auditAPI } from '../services/api';
import { toast } from './ui';

const PAGE_SIZE = 50;

const DATE_RANGES = [
  { id: 'all', label: 'All time' },
  { id: 'today', label: 'Today' },
  { id: 'week', label: 'Last 7 days' },
  { id: 'month', label: 'Last 30 days' },
];

const EMPTY_FILTERS = { search: '', action: '', module: '', status: '', range: 'all' };

const ACTION_STYLES = {
  LOGIN: 'bg-emerald-50 text-emerald-700 ring-emerald-200',
  LOGOUT: 'bg-slate-100 text-slate-600 ring-slate-200',
  SESSION_EXPIRED: 'bg-amber-50 text-amber-700 ring-amber-200',
  LOGIN_FAILED: 'bg-rose-50 text-rose-700 ring-rose-200',
  LOGIN_BLOCKED: 'bg-rose-100 text-rose-800 ring-rose-300',
  CREATE: 'bg-blue-50 text-blue-700 ring-blue-200',
  BULK_CREATE: 'bg-blue-50 text-blue-700 ring-blue-200',
  UPDATE: 'bg-indigo-50 text-indigo-700 ring-indigo-200',
  MEMBER_ADD: 'bg-blue-50 text-blue-700 ring-blue-200',
  MEMBER_UPDATE: 'bg-indigo-50 text-indigo-700 ring-indigo-200',
  MEMBER_REMOVE: 'bg-rose-50 text-rose-700 ring-rose-200',
  DELETE: 'bg-rose-50 text-rose-700 ring-rose-200',
  DEACTIVATE: 'bg-orange-50 text-orange-700 ring-orange-200',
  ACTIVATE: 'bg-teal-50 text-teal-700 ring-teal-200',
  PERMISSION_CHANGE: 'bg-violet-50 text-violet-700 ring-violet-200',
  ROLE_ASSIGN: 'bg-violet-50 text-violet-700 ring-violet-200',
  PASSWORD_RESET: 'bg-amber-50 text-amber-700 ring-amber-200',
  PASSWORD_CHANGE: 'bg-amber-50 text-amber-700 ring-amber-200',
};

const humanize = (value = '') =>
  value.replace(/_/g, ' ').toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());

function rangeStart(range) {
  const now = new Date();
  if (range === 'today') {
    const start = new Date(now);
    start.setHours(0, 0, 0, 0);
    return start.toISOString();
  }
  if (range === 'week') return new Date(now.getTime() - 7 * 864e5).toISOString();
  if (range === 'month') return new Date(now.getTime() - 30 * 864e5).toISOString();
  return undefined;
}

function formatTime(iso) {
  if (!iso) return '';
  return new Date(iso).toLocaleString(undefined, {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

function formatValue(value) {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

function KeyValueList({ data }) {
  const entries = Object.entries(data || {});
  if (entries.length === 0) return null;
  return (
    <dl className="grid grid-cols-1 gap-x-4 gap-y-1 sm:grid-cols-[minmax(0,10rem)_1fr]">
      {entries.map(([key, value]) => (
        <div key={key} className="contents">
          <dt className="truncate font-medium text-slate-500">{humanize(key)}</dt>
          <dd className="mb-1 break-words text-slate-700 sm:mb-0">{formatValue(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

function LogDetails({ log }) {
  const details = log.details || {};
  const changes = details.changes || details.requested_changes;
  const snapshot = details.data || details.deleted || details.removed || details.target;
  const snapshotLabel = details.data
    ? 'Submitted data'
    : details.deleted
      ? 'Record before deletion'
      : details.removed
        ? 'Removed membership'
        : 'Target record';

  return (
    <div className="mt-3 space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-[11.5px]">
      {details.error && (
        <p className="break-words text-rose-700">
          <strong>Error:</strong> {details.error}
        </p>
      )}

      {Array.isArray(changes) && changes.length > 0 && (
        <div>
          <p className="mb-1 font-semibold text-slate-700">
            {details.changes ? 'Permission changes' : 'Requested permission changes'}
          </p>
          <ul className="space-y-0.5">
            {changes.map((c) => (
              <li key={`${c.module}.${c.action}`} className="break-words text-slate-700">
                {c.module}.{c.action}: {c.old ? 'On' : 'Off'} → <strong>{c.new ? 'On' : 'Off'}</strong>
              </li>
            ))}
          </ul>
        </div>
      )}

      {changes && !Array.isArray(changes) && Object.keys(changes).length > 0 && (
        <div>
          <p className="mb-1 font-semibold text-slate-700">
            {details.changes ? 'Changes' : 'Requested changes'}
          </p>
          <ul className="space-y-0.5">
            {Object.entries(changes).map(([field, change]) => (
              <li key={field} className="break-words text-slate-700">
                <span className="font-medium">{humanize(field)}:</span>{' '}
                {'old' in (change || {}) && (
                  <>
                    <span className="text-slate-500 line-through">{formatValue(change.old)}</span> →{' '}
                  </>
                )}
                <strong>{formatValue(change?.new)}</strong>
              </li>
            ))}
          </ul>
        </div>
      )}

      {snapshot && typeof snapshot === 'object' && !Array.isArray(snapshot) && (
        <div>
          <p className="mb-1 font-semibold text-slate-700">{snapshotLabel}</p>
          <KeyValueList data={snapshot} />
        </div>
      )}

      {details.reason && (
        <p className="break-words text-slate-700">
          <strong>Reason:</strong> {details.reason}
        </p>
      )}

      <div className="grid grid-cols-1 gap-1 border-t border-slate-200 pt-2 text-slate-500 sm:grid-cols-2">
        <span className="break-all">
          {log.method} {log.path}
        </span>
        <span>
          HTTP {log.status_code}
          {log.duration_ms != null ? ` · ${log.duration_ms} ms` : ''}
        </span>
        {log.entity_id && <span className="break-all">Record ID: {log.entity_id}</span>}
        {log.ip_address && <span>IP: {log.ip_address}</span>}
        {log.user_agent && <span className="break-words sm:col-span-2">Browser: {log.user_agent}</span>}
      </div>
    </div>
  );
}

function downloadCsv(rows) {
  const header = ['Time', 'User', 'Username', 'Role', 'Action', 'Module', 'Target', 'Description', 'Result', 'IP'];
  const escape = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
  const lines = [header, ...rows.map((log) => [
    formatTime(log.created_at),
    log.full_name,
    log.username,
    log.role,
    humanize(log.action),
    log.module,
    log.entity_name,
    log.description,
    log.success ? 'Success' : 'Failed',
    log.ip_address,
  ])].map((row) => row.map(escape).join(','));

  const blob = new Blob(['\uFEFF' + lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `audit-logs-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

export function AuditLogsPanel() {
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [showFilters, setShowFilters] = useState(false);
  const [logs, setLogs] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState(null);
  const [options, setOptions] = useState({ actions: [], modules: [] });
  const [expanded, setExpanded] = useState(() => new Set());
  const requestId = useRef(0);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(filters.search.trim()), 350);
    return () => clearTimeout(timer);
  }, [filters.search]);

  const query = useMemo(
    () => ({
      search: debouncedSearch,
      action: filters.action,
      module: filters.module,
      status: filters.status,
      date_from: rangeStart(filters.range),
    }),
    [debouncedSearch, filters.action, filters.module, filters.status, filters.range]
  );

  const activeFilterCount =
    [filters.action, filters.module, filters.status].filter(Boolean).length + (filters.range !== 'all' ? 1 : 0);

  const loadFilterOptions = useCallback(() => {
    auditAPI
      .filters()
      .then((res) => setOptions({ actions: res.actions || [], modules: res.modules || [] }))
      .catch(() => {});
  }, []);

  const load = useCallback(
    async (offset = 0) => {
      const id = ++requestId.current;
      if (offset === 0) setLoading(true);
      else setLoadingMore(true);
      setError(null);

      try {
        const res = await auditAPI.list({ ...query, limit: PAGE_SIZE, offset });
        if (id !== requestId.current) return;
        setTotal(res.total || 0);
        setLogs((prev) => (offset === 0 ? res.items || [] : [...prev, ...(res.items || [])]));
        if (offset === 0) setExpanded(new Set());
      } catch (err) {
        if (id !== requestId.current) return;
        setError(
          err.status === 403
            ? 'You do not have permission to view audit logs. Ask an administrator to enable "Audit Logs → View" for your role.'
            : err.message || 'Failed to load audit logs'
        );
      } finally {
        if (id === requestId.current) {
          setLoading(false);
          setLoadingMore(false);
        }
      }
    },
    [query]
  );

  useEffect(() => {
    load(0);
  }, [load]);

  useEffect(() => {
    loadFilterOptions();
  }, [loadFilterOptions]);

  const refresh = () => {
    load(0);
    loadFilterOptions();
  };

  const toggleExpanded = (id) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const handleExport = () => {
    if (logs.length === 0) {
      toast('No audit entries to export', 'info');
      return;
    }
    downloadCsv(logs);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 animate-fade-up sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <h2 className="text-base font-semibold text-navy-900 sm:text-lg">Audit Trail</h2>
          <p className="text-xs text-slate-500">
            Every sign-in, sign-out and change made in the system.{' '}
            {!loading && !error && (
              <span className="font-medium text-slate-600">
                {total} {total === 1 ? 'entry' : 'entries'}
                {activeFilterCount || debouncedSearch ? ' match' : ''}
              </span>
            )}
          </p>
        </div>
        <div className="grid grid-cols-3 gap-2 sm:flex">
          <button
            type="button"
            onClick={() => setShowFilters((v) => !v)}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-line px-3 py-2 text-[12.5px] font-medium text-slate-600 transition-all hover:bg-slate-50"
          >
            <Filter className="h-4 w-4" />
            Filters
            {activeFilterCount > 0 && (
              <span className="rounded-full bg-navy-900 px-1.5 text-[10px] font-semibold text-white">
                {activeFilterCount}
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={refresh}
            disabled={loading}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-line px-3 py-2 text-[12.5px] font-medium text-slate-600 transition-all hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={handleExport}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-line px-3 py-2 text-[12.5px] font-medium text-slate-600 transition-all hover:bg-slate-50"
          >
            <Download className="h-4 w-4" />
            Export
          </button>
        </div>
      </div>

      <div className="relative animate-fade-up">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <input
          type="text"
          placeholder="Search by user, target or description..."
          value={filters.search}
          onChange={(e) => setFilters((f) => ({ ...f, search: e.target.value }))}
          className="input-base w-full pl-9"
        />
      </div>

      {showFilters && (
        <div className="card animate-fade-up space-y-3 p-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-600">Action</label>
              <select
                value={filters.action}
                onChange={(e) => setFilters((f) => ({ ...f, action: e.target.value }))}
                className="input-base w-full"
              >
                <option value="">All actions</option>
                {options.actions.map((a) => (
                  <option key={a} value={a}>
                    {humanize(a)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-600">Module</label>
              <select
                value={filters.module}
                onChange={(e) => setFilters((f) => ({ ...f, module: e.target.value }))}
                className="input-base w-full"
              >
                <option value="">All modules</option>
                {options.modules.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-600">Result</label>
              <select
                value={filters.status}
                onChange={(e) => setFilters((f) => ({ ...f, status: e.target.value }))}
                className="input-base w-full"
              >
                <option value="">Success and failed</option>
                <option value="success">Success only</option>
                <option value="failed">Failed only</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-600">Date range</label>
              <select
                value={filters.range}
                onChange={(e) => setFilters((f) => ({ ...f, range: e.target.value }))}
                className="input-base w-full"
              >
                {DATE_RANGES.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
          {(activeFilterCount > 0 || filters.search) && (
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => setFilters(EMPTY_FILTERS)}
                className="text-[12px] font-medium text-blue-600 hover:text-blue-700"
              >
                Clear all filters
              </button>
            </div>
          )}
        </div>
      )}

      {error && (
        <div className="flex items-start gap-3 rounded-lg border border-rose-200 bg-rose-50 p-4 animate-fade-up">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
          <div className="min-w-0">
            <p className="text-sm font-medium text-rose-900">Could not load audit logs</p>
            <p className="mt-1 break-words text-xs text-rose-700">{error}</p>
            <button type="button" onClick={refresh} className="mt-2 text-sm font-medium text-rose-600 hover:text-rose-700">
              Try again
            </button>
          </div>
        </div>
      )}

      {loading && logs.length === 0 && !error && (
        <div className="flex items-center justify-center p-10 text-slate-600 animate-fade-up">
          <Loader className="mr-3 h-6 w-6 animate-spin text-blue-500" />
          Loading audit logs...
        </div>
      )}

      {!loading && !error && logs.length === 0 && (
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-10 text-center animate-fade-up">
          <History className="mx-auto mb-3 h-10 w-10 text-slate-300" />
          <p className="text-sm font-medium text-slate-600">No audit entries found</p>
          <p className="mt-1 text-xs text-slate-500">
            {activeFilterCount || debouncedSearch
              ? 'Try clearing the filters.'
              : 'Activity will appear here as soon as users sign in or change data.'}
          </p>
        </div>
      )}

      {logs.length > 0 && (
        <div className={`space-y-2.5 ${loading ? 'opacity-60' : ''}`}>
          {logs.map((log) => {
            const isOpen = expanded.has(log.id);
            const who = log.full_name || log.username || 'Unknown user';
            return (
              <div key={log.id} className="card p-3 transition-all hover:shadow-card sm:p-4">
                <div className="flex items-start gap-3">
                  {log.success ? (
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
                  ) : (
                    <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-500" />
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span
                        className={`rounded-md px-1.5 py-0.5 text-[10.5px] font-semibold ring-1 ring-inset ${
                          ACTION_STYLES[log.action] || 'bg-slate-100 text-slate-600 ring-slate-200'
                        }`}
                      >
                        {humanize(log.action)}
                      </span>
                      <span className="text-[11px] font-medium text-slate-500">{log.module}</span>
                      <span className="w-full text-[11px] text-slate-400 sm:ml-auto sm:w-auto sm:whitespace-nowrap">
                        {formatTime(log.created_at)}
                      </span>
                    </div>
                    <p className="mt-1.5 break-words text-[13px] text-navy-900">{log.description}</p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-500">
                      <span className="min-w-0 break-words">
                        By <strong className="text-slate-700">{who}</strong>
                        {log.username && log.full_name ? ` (${log.username})` : ''}
                        {log.role ? ` · ${log.role}` : ''}
                      </span>
                      {log.ip_address && <span>IP {log.ip_address}</span>}
                      <button
                        type="button"
                        onClick={() => toggleExpanded(log.id)}
                        className="inline-flex items-center gap-0.5 font-medium text-blue-600 hover:text-blue-700"
                      >
                        {isOpen ? 'Hide details' : 'Details'}
                        {isOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                      </button>
                    </div>
                    {isOpen && <LogDetails log={log} />}
                  </div>
                </div>
              </div>
            );
          })}

          {logs.length < total && (
            <div className="flex justify-center pt-1">
              <button
                type="button"
                onClick={() => load(logs.length)}
                disabled={loadingMore}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg border border-line px-4 py-2 text-[12.5px] font-medium text-slate-600 transition-all hover:bg-slate-50 disabled:opacity-50 sm:w-auto"
              >
                {loadingMore && <Loader className="h-4 w-4 animate-spin" />}
                Load more ({total - logs.length} remaining)
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
