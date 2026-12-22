import { useEffect, useMemo, useRef, useState } from 'react';
import { useContext } from 'react';
import {
  LayoutDashboard, Users, FileText, ClipboardList, Contact, CalendarClock,
  PackageSearch, Search, Plus, Bell, Menu, X, ChevronLeft, BriefcaseBusiness, LogOut, Settings, Award, UserPlus,
} from 'lucide-react';
import { toast } from './ui';
import { ChangePasswordModal } from './ChangePasswordModal';
import { PermissionContext } from '../context/PermissionContext';
import { useBusinessUnit } from '../context/BusinessUnitContext';
import { useAuth } from '../context/AuthContext';
import { employeeAPI, recruitmentAPI } from '../services/api';
import { toCandidateView } from '../utils/candidateView';
import { BUSINESS_UNIT_LABELS, OPERATIONS, TECH } from '../data/businessUnit';

export const NAV = [
  { id: 'dashboard', label: 'Executive Dashboard', icon: LayoutDashboard, group: 'Overview' },
  { id: 'recruitment', label: 'Recruitment & Walk-Ins', icon: Users, group: 'Hiring' },
  { id: 'evaluation', label: 'Interview Evaluation', icon: FileText, group: 'Hiring' },
  { id: 'reports', label: 'Daily HR Reports', icon: ClipboardList, group: 'Hiring' },
  { id: 'employees', label: 'Employee Directory', icon: Contact, group: 'People' },
  { id: 'attendance', label: 'Attendance & Leave', icon: CalendarClock, group: 'People' },
  { id: 'assets', label: 'Assets & Exit Clearance', icon: PackageSearch, group: 'People' },
  { id: 'annualAppraisal', label: 'Annual Appraisal', icon: Award, group: 'People' },
  { id: 'probation', label: 'Probation & Onboarding', icon: UserPlus, group: 'People' },
  { id: 'communication', label: 'Communication & Onboarding', icon: BriefcaseBusiness, group: 'Communication' },
  { id: 'administration', label: 'System Administration', icon: Settings, group: 'Admin' },
  // ✅ REMOVED: organizationTree - Use the one on Dashboard instead
];

export function Shell({ active, onNavigate, onOpenCandidate, onOpenEmployee, onLogout, onLogWalkIn, children }) {
  // ✅ Get permissions from context to filter modules
  const permissionContext = useContext(PermissionContext);
  const canView = permissionContext?.canView || (() => true); // Fallback if context not available
  
  // ✅ Get user data from auth context
  const { user, logout } = useAuth();
  const { active: businessUnit, setActive: setBusinessUnit, canSwitch, label: unitLabel } = useBusinessUnit();
  
  const [collapsed, setCollapsed] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const [notifs, setNotifs] = useState(false);
  const [profileMenu, setProfileMenu] = useState(false);
  const [showChangePassword, setShowChangePassword] = useState(false);
  const [q, setQ] = useState('');
  const inputRef = useRef(null);
  const profileMenuRef = useRef(null);
  const notifMenuRef = useRef(null);

  // ✅ Protected navigation - check permission before navigating
  const handleNavigation = (moduleId) => {
    if (!canView(moduleId)) {
      toast(`You don't have permission to access this module`, 'error');
      return;
    }
    onNavigate(moduleId);
  };

  useEffect(() => {
    const h = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPalette(true);
      }
      if (e.key === 'Escape') {
        setPalette(false);
        setProfileMenu(false);
        setNotifs(false);
      }
    };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, []);

  // The header blur makes position:fixed cover only the header, so an outside click
  // never reaches the menu backdrop. Listen on the document instead.
  useEffect(() => {
    if (!profileMenu && !notifs) return undefined;
    const onPointerDown = (event) => {
      if (profileMenu && profileMenuRef.current && !profileMenuRef.current.contains(event.target)) {
        setProfileMenu(false);
      }
      if (notifs && notifMenuRef.current && !notifMenuRef.current.contains(event.target)) {
        setNotifs(false);
      }
    };
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, [profileMenu, notifs]);

  useEffect(() => {
    if (palette) setTimeout(() => inputRef.current?.focus(), 30);
  }, [palette]);

  useEffect(() => setDrawer(false), [active]);

  const groups = useMemo(() => {
    const m = new Map();
    // ✅ FILTER: Only include modules where user has VIEW permission
    NAV.forEach((n) => {
      // Check if user has view permission for this module
      const hasViewPermission = canView(n.id);
      
      // Only add if user has view permission
      if (hasViewPermission) {
        if (!m.has(n.group)) m.set(n.group, []);
        m.get(n.group).push(n);
      }
    });
    return [...m.entries()];
  }, [canView]);

  const [searching, setSearching] = useState(false);
  const runSearch = async () => {
    const term = q.trim();
    if (!term) {
      toast('Type a name, phone number, employee ID or reference to search');
      return;
    }
    if (!canView('recruitment') && !canView('employees')) {
      toast("You don't have permission to search people", 'error');
      return;
    }
    if (searching) return;
    setSearching(true);
    try {
      if (canView('recruitment')) {
        const res = await recruitmentAPI.listCandidates({ search: term, limit: 1 });
        const hit = res?.items?.[0];
        if (hit) {
          onOpenCandidate(toCandidateView(hit));
          setPalette(false);
          setQ('');
          return;
        }
      }
      if (canView('employees') && onOpenEmployee) {
        const res = await employeeAPI.list({ search: term, status: 'all', limit: 1 });
        const person = res?.items?.[0];
        if (person) {
          onOpenEmployee(person.id);
          setPalette(false);
          setQ('');
          return;
        }
      }
      toast('No candidate or employee matched that search');
    } catch (err) {
      toast(err.message || 'Search failed. Please try again.', 'error');
    } finally {
      setSearching(false);
    }
  };

  const navEl = (
    <nav className="flex flex-1 flex-col gap-6 overflow-y-auto px-3 py-6">
      {groups.map(([group, items]) => (
        <div key={group}>
          {!collapsed && (
            <p className="px-3 pb-2 text-[10px] font-bold uppercase tracking-[0.14em] text-slate-500">{group}</p>
          )}
          <div className="space-y-1">
            {items.map(({ id, label, icon: Icon }) => {
              const on = active === id;
              return (
                <button
                  key={id}
                  onClick={() => handleNavigation(id)}
                  title={collapsed ? label : undefined}
                  className={`group relative flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all duration-200 ${
                    on ? 'bg-white/10 text-white' : 'text-slate-400 hover:bg-white/5 hover:text-slate-100'
                  }`}
                >
                  {on && (
                    <span className="absolute left-0 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full bg-gold-500" />
                  )}
                  <Icon className={`h-[18px] w-[18px] shrink-0 ${on ? 'text-gold-400' : ''}`} />
                  {!collapsed && <span className="truncate">{label}</span>}
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );

  const mobilePrimary = useMemo(() => {
    const allowed = NAV.filter((n) => canView(n.id));
    return allowed.slice(0, 4);
  }, [canView]);

  return (
    <div className="min-h-dvh max-w-[100vw] overflow-x-clip bg-canvas">
      {/* Desktop sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 hidden flex-col bg-navy-900 shadow-drawer transition-all duration-300 lg:flex ${
          collapsed ? 'w-[76px]' : 'w-[264px]'
        }`}
      >
        <div
          className="pointer-events-none absolute inset-x-0 top-0 h-40"
          style={{ background: 'radial-gradient(420px 160px at 20% 0%, rgb(234 179 8 / 0.16), transparent 70%)' }}
        />
        <div className={`relative flex items-center gap-3 px-5 pb-2 pt-6 ${collapsed ? 'justify-center px-0' : ''}`}>
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-gold-400 to-gold-600 shadow-gold">
            <BriefcaseBusiness className="h-5 w-5 text-navy-900" />
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <p className="truncate font-display text-sm font-semibold tracking-wide text-white">VAIBHAV VYAPAAR</p>
              <p className="text-[11px] font-medium tracking-wide text-gold-400/90">HR Portal</p>
            </div>
          )}
        </div>
        {navEl}
        <div className="relative border-t border-white/10 p-3">
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="flex w-full items-center justify-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-slate-400 transition-colors hover:bg-white/5 hover:text-white"
          >
            <ChevronLeft className={`h-4 w-4 transition-transform duration-300 ${collapsed ? 'rotate-180' : ''}`} />
            {!collapsed && 'Collapse'}
          </button>
        </div>
      </aside>

      {/* Mobile drawer */}
      {drawer && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 animate-fade-in bg-navy-950/60 backdrop-blur-sm" onClick={() => setDrawer(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-[min(280px,88vw)] flex-col bg-navy-900 shadow-drawer safe-pb">
            <div className="flex items-center justify-between px-5 pt-[max(1.5rem,env(safe-area-inset-top))]">
              <div className="flex min-w-0 items-center gap-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-gold-400 to-gold-600">
                  <BriefcaseBusiness className="h-4 w-4 text-navy-900" />
                </div>
                <div className="min-w-0">
                  <p className="truncate font-display text-sm font-semibold text-white">VAIBHAV VYAPAAR</p>
                  <p className="text-[10px] text-gold-400/90">HR Portal</p>
                </div>
              </div>
              <button onClick={() => setDrawer(false)} className="rounded-lg p-2 text-slate-400 hover:bg-white/10 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-6">
              {NAV.map(({ id, label, icon: Icon }) => {
                // ✅ FILTER: Only show modules where user has VIEW permission
                if (!canView(id)) return null;
                
                const on = active === id;
                return (
                  <button
                    key={id}
                    onClick={() => handleNavigation(id)}
                    className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium ${
                      on ? 'bg-white/10 text-white' : 'text-slate-400 hover:bg-white/5 hover:text-white'
                    }`}
                  >
                    <Icon className={`h-[18px] w-[18px] shrink-0 ${on ? 'text-gold-400' : ''}`} />
                    <span className="truncate">{label}</span>
                  </button>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      {/* Main column */}
      <div className={`flex min-h-dvh max-w-full flex-col overflow-x-clip transition-all duration-300 ${collapsed ? 'lg:pl-[76px]' : 'lg:pl-[264px]'}`}>
        {/* Glass header */}
        <header className="sticky top-0 z-30 border-b border-line/70 bg-white/75 shadow-[0_1px_0_0_rgb(255_255_255_/_0.6)_inset] backdrop-blur-xl">
          <div className="flex items-center gap-2 px-3 py-3 sm:gap-3 sm:px-4 md:px-8">
            <button
              onClick={() => setDrawer(true)}
              className="shrink-0 rounded-xl border border-line bg-white p-2 text-navy-800 shadow-card transition hover:shadow-lift lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <button
              onClick={() => setPalette(true)}
              className="group flex min-w-0 flex-1 items-center gap-2.5 rounded-xl border border-line bg-white px-3 py-2 text-left text-sm text-slate-400 shadow-card transition-all hover:border-navy-900/20 hover:shadow-lift sm:px-3.5 md:max-w-md"
            >
              <Search className="h-4 w-4 shrink-0" />
              <span className="truncate hidden sm:inline">Search candidates, employees…</span>
              <span className="truncate sm:hidden">Search…</span>
              <kbd className="ml-auto hidden rounded-md border border-line bg-canvas px-1.5 py-0.5 text-[10px] font-semibold text-slate-500 md:inline">
                ⌘K
              </kbd>
            </button>
            {canSwitch ? (
              <div
                className="hidden shrink-0 items-center rounded-xl border border-line bg-white p-1 shadow-card sm:inline-flex"
                role="group"
                aria-label="Business unit"
              >
                {[OPERATIONS, TECH].map((unit) => (
                  <button
                    key={unit}
                    type="button"
                    onClick={() => setBusinessUnit(unit)}
                    className={`rounded-lg px-2.5 py-1.5 text-[11px] font-bold transition ${
                      businessUnit === unit
                        ? 'bg-navy-900 text-gold-400 shadow-card'
                        : 'text-slate-500 hover:text-navy-900'
                    }`}
                  >
                    {BUSINESS_UNIT_LABELS[unit]}
                  </button>
                ))}
              </div>
            ) : (
              unitLabel && (
                <span className="hidden shrink-0 rounded-xl border border-line bg-white px-2.5 py-1.5 text-[11px] font-bold text-navy-800 shadow-card sm:inline">
                  {unitLabel}
                </span>
              )
            )}
            {onLogWalkIn && (
              <>
                <button onClick={onLogWalkIn} className="btn-gold hidden shrink-0 lg:inline-flex">
                  <Plus className="h-4 w-4" /> Log Walk-In Candidate
                </button>
                <button
                  onClick={onLogWalkIn}
                  className="btn-gold shrink-0 !px-2.5 lg:hidden"
                  aria-label="Log Walk-In Candidate"
                  title="Log Walk-In Candidate"
                >
                  <Plus className="h-5 w-5" />
                </button>
              </>
            )}
            <div className="relative shrink-0" ref={notifMenuRef}>
              <button
                onClick={() => {
                  setProfileMenu(false);
                  setNotifs((n) => !n);
                }}
                className="relative rounded-xl border border-line bg-white p-2 text-navy-800 shadow-card transition hover:shadow-lift"
                aria-label="Notifications"
              >
                <Bell className="h-5 w-5" />
              </button>
              {notifs && (
                  <div className="absolute right-0 z-20 mt-2 w-[min(20rem,calc(100vw-1.25rem))] animate-scale-in rounded-2xl border border-line bg-white p-2 shadow-lift">
                    <p className="px-3 py-2 text-[11px] font-bold uppercase tracking-wider text-slate-500">Approval alerts</p>
                    <div className="flex flex-col items-center gap-2 px-4 py-8 text-center">
                      <Bell className="h-6 w-6 text-slate-300" />
                      <p className="text-sm font-semibold text-navy-900">You&apos;re all caught up</p>
                      <p className="text-xs text-slate-500">Approval alerts will show up here.</p>
                    </div>
                  </div>
              )}
            </div>
            <div className="relative shrink-0" ref={profileMenuRef}>
              <button
                type="button"
                aria-expanded={profileMenu}
                aria-haspopup="menu"
                onClick={() => {
                  setNotifs(false);
                  setProfileMenu((open) => !open);
                }}
                className="flex max-w-[9.5rem] items-center gap-2 rounded-full border border-line bg-white py-1 pl-1 pr-2 shadow-card transition-shadow hover:shadow-lift sm:max-w-none sm:gap-2.5 sm:pr-3"
              >
                {/* User Avatar - First letters of name */}
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-navy-900 text-xs font-bold text-gold-400">
                  {user?.full_name 
                    ? user.full_name.split(' ').map(n => n[0]).join('').substring(0, 2).toUpperCase()
                    : user?.username?.substring(0, 2).toUpperCase() || 'U'
                  }
                </span>
                {/* User Name and Role - From actual auth context */}
                <span className="hidden min-w-0 text-left sm:block">
                  <span className="block truncate text-xs font-bold leading-tight text-navy-900">
                    {user?.full_name || user?.username || 'User'}
                  </span>
                  <span className="block truncate text-[10px] leading-tight text-slate-500">
                    {user?.role || 'User'}
                  </span>
                </span>
              </button>

              {profileMenu && (
                  <div role="menu" className="absolute right-0 z-20 mt-2 w-[min(12rem,calc(100vw-1.25rem))] animate-scale-in overflow-hidden rounded-xl border border-line bg-white shadow-lift">
                    {/* Profile Header with actual user data */}
                    <div className="border-b border-line px-4 py-3">
                      <p className="truncate text-sm font-bold text-navy-900">
                        {user?.full_name || user?.username || 'User'}
                      </p>
                      <p className="truncate text-xs text-slate-500">
                        {user?.role || 'User'}
                      </p>
                    </div>
                    
                    {/* Change Password Button */}
                    <button
                      onClick={() => {
                        setProfileMenu(false);
                        setShowChangePassword(true);
                      }}
                      className="w-full flex items-center gap-3 px-4 py-3 text-sm font-medium text-navy-800 hover:bg-canvas transition-colors border-b border-line"
                    >
                      <Settings className="h-4 w-4" />
                      Change Password
                    </button>
                    
                    {/* Sign Out Button */}
                    <button
                      onClick={() => {
                        setProfileMenu(false);
                        logout();
                        onLogout();
                      }}
                      className="w-full flex items-center gap-3 px-4 py-3 text-sm font-medium text-red-600 hover:bg-red-50 transition-colors"
                    >
                      <LogOut className="h-4 w-4" />
                      Sign Out
                    </button>
                  </div>
              )}
            </div>
          </div>
        </header>

        <main className="min-w-0 flex-1 overflow-x-clip pb-[calc(4.75rem+env(safe-area-inset-bottom))] md:pb-10">
          {children}
        </main>

        {/* Mobile bottom nav */}
        <nav className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-white/90 backdrop-blur-xl safe-pb md:hidden">
          <div className="grid grid-cols-5">
            {mobilePrimary.map(({ id, label, icon: Icon }) => {
              const on = active === id;
              return (
                <button
                  key={id}
                  onClick={() => handleNavigation(id)}
                  className={`flex min-w-0 flex-col items-center gap-1 py-2 text-[9px] font-semibold transition-colors ${
                    on ? 'text-navy-900' : 'text-slate-400'
                  }`}
                >
                  <span className={`rounded-lg px-2.5 py-1 ${on ? 'bg-gold-500/15' : ''}`}>
                    <Icon className={`h-5 w-5 ${on ? 'text-gold-600' : ''}`} />
                  </span>
                  <span className="max-w-full truncate px-0.5">{label.split(' ')[0].replace('&', '')}</span>
                </button>
              );
            })}
            <button
              onClick={() => setDrawer(true)}
              className={`flex min-w-0 flex-col items-center gap-1 py-2 text-[9px] font-semibold transition-colors ${
                drawer || !mobilePrimary.some((n) => n.id === active) ? 'text-navy-900' : 'text-slate-400'
              }`}
            >
              <span className={`rounded-lg px-2.5 py-1 ${drawer || !mobilePrimary.some((n) => n.id === active) ? 'bg-gold-500/15' : ''}`}>
                <Menu className={`h-5 w-5 ${drawer || !mobilePrimary.some((n) => n.id === active) ? 'text-gold-600' : ''}`} />
              </span>
              <span>More</span>
            </button>
          </div>
        </nav>
      </div>

      {/* Command palette */}
      {palette && (
        <div className="fixed inset-0 z-[90] flex items-start justify-center px-4 pt-[12vh]">
          <div className="absolute inset-0 animate-fade-in bg-navy-950/50 backdrop-blur-sm" onClick={() => setPalette(false)} />
          <div className="relative w-full max-w-lg animate-scale-in overflow-hidden rounded-2xl border border-line bg-white shadow-lift">
            <div className="flex items-center gap-3 border-b border-line px-4">
              <Search className="h-4 w-4 text-slate-400" />
              <input
                ref={inputRef}
                value={q}
                onChange={(e) => setQ(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && runSearch()}
                placeholder="Search candidates or employees…"
                className="w-full bg-transparent py-4 text-sm text-navy-900 placeholder:text-slate-400 focus:outline-none"
              />
              <kbd className="rounded-md border border-line bg-canvas px-1.5 py-0.5 text-[10px] font-semibold text-slate-500">ESC</kbd>
            </div>
            <div className="max-h-72 overflow-y-auto p-2">
              <p className="px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">Quick actions</p>
              {NAV.filter((n) => canView(n.id)).map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  onClick={() => {
                    handleNavigation(id);
                    setPalette(false);
                  }}
                  className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-navy-800 transition-colors hover:bg-canvas"
                >
                  <Icon className="h-4 w-4 text-slate-400" />
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Change Password Modal */}
      <ChangePasswordModal
        isOpen={showChangePassword}
        onClose={() => setShowChangePassword(false)}
      />
    </div>
  );
}
