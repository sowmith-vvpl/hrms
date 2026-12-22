/**
 * Which exit interview is open on this screen (the "hand the tablet to the employee" mode).
 *
 * It is kept in sessionStorage - this browser tab only, never sent anywhere - so that reloading the
 * page puts the person back on the same form instead of on HR's menus. It holds an id and nothing
 * the employee wrote. The kiosk itself is drawn once, in App.jsx, and any screen can open it.
 */

const KEY = 'vv.exitKiosk';
const EVENT = 'vv:exit-kiosk';

export function readKiosk() {
  try {
    const value = JSON.parse(sessionStorage.getItem(KEY) || 'null');
    return value && Number.isInteger(value.interviewId) && value.interviewId > 0 ? value : null;
  } catch {
    return null;
  }
}

function write(value) {
  try {
    if (value) sessionStorage.setItem(KEY, JSON.stringify(value));
    else sessionStorage.removeItem(KEY);
  } catch {
    /* storage unavailable: the kiosk still works, it just will not survive a reload */
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: value }));
}

/** @param {number} interviewId @param {() => void} [onClosed] called once when the kiosk is closed */
export function openKiosk(interviewId, onClosed) {
  closedCallbacks.length = 0;
  if (onClosed) closedCallbacks.push(onClosed);
  write({ interviewId });
}

const closedCallbacks = [];

export function closeKiosk() {
  write(null);
  const callbacks = closedCallbacks.splice(0);
  callbacks.forEach((fn) => { try { fn(); } catch { /* a screen that is gone has nothing to refresh */ } });
}

/** Subscribe to open/close. Returns the unsubscribe function. */
export function onKioskChange(listener) {
  const handler = () => listener(readKiosk());
  window.addEventListener(EVENT, handler);
  return () => window.removeEventListener(EVENT, handler);
}
