import { useCallback, useEffect, useRef, useState } from 'react';
import { FileText, Loader2, Printer, Plus, RefreshCw } from 'lucide-react';
import { letterAPI } from '../../services/api';
import { formatDay } from '../../utils/employeeView';

/**
 * Letters for one employee: a button to generate a new one and the ones already issued,
 * each of which can be printed again exactly as it was. Only drawn for people with the
 * "Generate letters" permission.
 */
export function EmployeeLetters({ employee, onGenerate, onOpen, refreshKey }) {
  const [items, setItems] = useState([]);
  const [state, setState] = useState('loading'); // loading | ready | error
  const requestId = useRef(0);

  const load = useCallback(() => {
    const mine = ++requestId.current;
    setState('loading');
    letterAPI
      .forEmployee(employee.id)
      .then((data) => {
        if (mine !== requestId.current) return;
        setItems(data.items || []);
        setState('ready');
      })
      .catch(() => {
        if (mine === requestId.current) setState('error');
      });
  }, [employee.id]);

  useEffect(() => { load(); }, [load, refreshKey]);

  return (
    <section>
      <div className="flex items-center justify-between gap-3">
        <h3 className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">
          <FileText className="h-3.5 w-3.5" /> Letters
        </h3>
        <button type="button" className="btn-ghost inline-flex items-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={onGenerate}>
          <Plus className="h-3.5 w-3.5" /> Generate letter
        </button>
      </div>

      <div className="mt-3 space-y-2">
        {state === 'loading' && (
          <p className="flex items-center gap-2 text-xs text-slate-500"><Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading letters…</p>
        )}
        {state === 'error' && (
          <button type="button" className="inline-flex items-center gap-1.5 text-xs font-semibold text-rose-600" onClick={load}>
            <RefreshCw className="h-3.5 w-3.5" /> Could not load letters. Try again
          </button>
        )}
        {state === 'ready' && items.length === 0 && (
          <p className="rounded-xl border border-dashed border-line px-3.5 py-3 text-xs text-slate-500">
            No letters generated for this person yet.
          </p>
        )}
        {state === 'ready' && items.map((letter) => (
          <div key={letter.id} className="flex items-center justify-between gap-3 rounded-xl border border-line bg-canvas/60 px-3.5 py-3">
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-navy-900">{letter.title}</p>
              <p className="truncate text-[11px] text-slate-500">
                Dated <span className="num">{formatDay(letter.letter_date)}</span>
                {letter.created_by_name ? ` · by ${letter.created_by_name}` : ''}
              </p>
            </div>
            <button type="button" className="btn-ghost inline-flex shrink-0 items-center gap-1.5 !px-3 !py-1.5 text-xs" onClick={() => onOpen(letter)}>
              <Printer className="h-3.5 w-3.5" /> Open
            </button>
          </div>
        ))}
      </div>
    </section>
  );
}
