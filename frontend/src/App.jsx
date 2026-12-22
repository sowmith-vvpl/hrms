import { Suspense, lazy, useState, useEffect, useRef, useCallback } from 'react';
import { AuthProvider, useAuth } from './context/AuthContext';
import { PermissionProvider } from './context/PermissionContext';
import { BusinessUnitProvider, useBusinessUnit } from './context/BusinessUnitContext';
import { Shell } from './components/Shell';
import { ProtectedScreen } from './components/ProtectedScreen';
import { ConfirmHost, ToastHost, confirmDialog } from './components/ui';
import { usePermission } from './context/PermissionContext';
import { NEW_WALKIN_ID } from './data/types';
import { closeKiosk, onKioskChange, readKiosk } from './utils/exitKiosk';

const Login = lazy(() => import('./screens/Login'));
const Dashboard = lazy(() => import('./screens/Dashboard').then((m) => ({ default: m.Dashboard })));
const Ats = lazy(() => import('./screens/Ats').then((m) => ({ default: m.Ats })));
const CandidateDrawer = lazy(() => import('./screens/Ats').then((m) => ({ default: m.CandidateDrawer })));
const EvalForm = lazy(() => import('./screens/EvalForm').then((m) => ({ default: m.EvalForm })));
const MyInterviews = lazy(() => import('./screens/MyInterviews').then((m) => ({ default: m.MyInterviews })));
const Reports = lazy(() => import('./screens/Reports').then((m) => ({ default: m.Reports })));
const Directory = lazy(() => import('./screens/People').then((m) => ({ default: m.Directory })));
const Attendance = lazy(() => import('./screens/Attendance').then((m) => ({ default: m.Attendance })));
const Assets = lazy(() => import('./screens/Assets').then((m) => ({ default: m.Assets })));
const AnnualAppraisal = lazy(() => import('./screens/AnnualAppraisal').then((m) => ({ default: m.AnnualAppraisal })));
const Probation = lazy(() => import('./screens/Probation').then((m) => ({ default: m.Probation })));
const Administration = lazy(() => import('./screens/Administration'));
const Communication = lazy(() => import('./screens/Communication').then((m) => ({ default: m.Communication })));
const ExitInterviewKiosk = lazy(() => import('./screens/directory/ExitInterviewKiosk').then((m) => ({ default: m.ExitInterviewKiosk })));

function ScreenFallback() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center">
      <div className="h-10 w-10 animate-spin rounded-full border-2 border-slate-200 border-t-gold-500" />
    </div>
  );
}

/**
 * AppContent - Main app content that uses auth and permission contexts
 */
function AppContent() {
  const { isAuthenticated, isLoading, logout, setSession, user, token } = useAuth();
  const [screen, setScreen] = useState('dashboard');
  const [drawerCand, setDrawerCand] = useState(null);
  const [evalId, setEvalId] = useState(null);
  const [directoryPrefill, setDirectoryPrefill] = useState(null);
  const [openEmployeeId, setOpenEmployeeId] = useState(null);
  const { canCreate, canView } = usePermission();
  const { active: businessUnit } = useBusinessUnit();

  useEffect(() => {
    setDrawerCand(null);
    setEvalId(null);
    setDirectoryPrefill(null);
    setOpenEmployeeId(null);
  }, [businessUnit]);

  // The exit interview in "hand the tablet over" mode sits above everything, and survives a reload
  const [kiosk, setKiosk] = useState(readKiosk);
  useEffect(() => onKioskChange(setKiosk), []);

  // Unsaved-work guard for the walk-in sheet (the sheet reports whether it has unsaved changes)
  const sheetDirtyRef = useRef(false);
  const [sheetKey, setSheetKey] = useState(0);
  // Bumped whenever a candidate is saved or moved, so the pipeline reloads fresh data
  const [pipelineVersion, setPipelineVersion] = useState(0);
  const refreshPipeline = useCallback(() => setPipelineVersion((v) => v + 1), []);
  const handleSheetDirty = useCallback((dirty) => {
    sheetDirtyRef.current = dirty;
  }, []);
  const confirmDiscardSheet = async () => {
    if (!sheetDirtyRef.current) return true;
    return confirmDialog({
      title: 'Unsaved changes',
      message: 'This evaluation sheet has changes that are not saved. Leave without saving?',
      confirmLabel: 'Leave',
      cancelLabel: 'Stay',
      tone: 'default',
    });
  };

  // "Log Walk-In Candidate" is offered only to users who may create recruitment records
  // AND open the evaluation sheet it leads to (so the click never dead-ends).
  const canLogWalkIn = canCreate('recruitment') && canView('evaluation');

  const handleLogout = () => {
    closeKiosk();
    logout();
    setScreen('dashboard');
    setDrawerCand(null);
    setEvalId(null);
  };

  const openEval = (c) => {
    setDrawerCand(null);
    setEvalId(c.id);
    setScreen('evaluation');
  };

  // Single entry point used by every "Log Walk-In Candidate" button: opens a blank sheet.
  const openNewWalkIn = async () => {
    if (!canLogWalkIn) return;
    if (screen === 'evaluation') {
      // Already on a sheet: ask before replacing unsaved work, then start a fresh blank one
      if (!(await confirmDiscardSheet())) return;
      sheetDirtyRef.current = false;
      if (evalId === NEW_WALKIN_ID) setSheetKey((k) => k + 1);
    }
    setDrawerCand(null);
    setEvalId(NEW_WALKIN_ID);
    setScreen('evaluation');
    window.scrollTo({ top: 0 });
  };

  // Leaving an open evaluation sheet (for any other screen, or back to the Interview Evaluation list)
  // with unsaved changes: confirm first. Opening "Interview Evaluation" from the menu always lands on
  // the person's own list; a specific sheet is opened from there or from the Recruitment pipeline.
  const navigate = async (s) => {
    if (screen === 'evaluation' && evalId !== null) {
      if (!(await confirmDiscardSheet())) return;
      sheetDirtyRef.current = false;
    }
    setEvalId(null);
    setScreen(s);
    window.scrollTo({ top: 0 });
  };

  // "Close" on the sheet: HR goes back to the pipeline, interviewers to their own list
  const closeSheet = () => navigate(canView('recruitment') ? 'recruitment' : 'evaluation');

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-50 to-slate-100">
        <div className="text-center">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-full bg-gold-500/10 mb-4">
            <div className="w-12 h-12 border-3 border-slate-200 border-t-gold-500 rounded-full animate-spin" />
          </div>
          <p className="text-slate-600 font-medium">Loading...</p>
        </div>
      </div>
    );
  }

  // SECURITY: Check if actually authenticated (must have BOTH token AND user)
  if (!isAuthenticated || !token || !user) {
    return (
      <>
        <Suspense fallback={<ScreenFallback />}>
          <Login
          onLoginSuccess={(authResult) => {
            if (authResult?.access_token && authResult?.user) {
              setSession(authResult.access_token, authResult.user, authResult.rememberMe);
            }
            setScreen('dashboard');
          }}
          />
        </Suspense>
        <ToastHost />
        <ConfirmHost />
      </>
    );
  }

  return (
    <>
      <Shell 
        active={screen} 
        onNavigate={navigate} 
        onOpenCandidate={(c) => { 
          navigate('recruitment'); 
          setDrawerCand(c); 
        }}
        onOpenEmployee={(id) => {
          setOpenEmployeeId(id);
          navigate('employees');
        }} 
        onLogout={handleLogout}
        onLogWalkIn={canLogWalkIn ? openNewWalkIn : undefined}
      >
        <Suspense fallback={<ScreenFallback />}>
        {/* Dashboard - Protected */}
        {screen === 'dashboard' && (
          <ProtectedScreen module="dashboard">
            <Dashboard key={businessUnit} onNavigate={navigate} onOpenEval={openEval} />
          </ProtectedScreen>
        )}

        {/* Recruitment/ATS - Protected */}
        {screen === 'recruitment' && (
          <ProtectedScreen module="recruitment">
            <Ats
              key={businessUnit}
              onOpenCandidate={setDrawerCand}
              onOpenEval={openEval}
              onLogWalkIn={canLogWalkIn ? openNewWalkIn : undefined}
              refreshToken={pipelineVersion}
            />
          </ProtectedScreen>
        )}

        {/* Evaluation Form - Protected */}
        {screen === 'evaluation' && (
          <ProtectedScreen module="evaluation">
            {evalId === null ? (
              <MyInterviews key={businessUnit} onOpenSheet={openEval} refreshToken={pipelineVersion} />
            ) : (
              <EvalForm
                key={`${evalId}-${sheetKey}-${businessUnit}`}
                candidateId={evalId}
                onDirtyChange={handleSheetDirty}
                onSaved={refreshPipeline}
                onBack={closeSheet}
              />
            )}
          </ProtectedScreen>
        )}

        {/* Reports - Protected */}
        {screen === 'reports' && (
          <ProtectedScreen module="reports">
            <Reports key={businessUnit} />
          </ProtectedScreen>
        )}

        {/* Directory (Employees) - Protected */}
        {screen === 'employees' && (
          <ProtectedScreen module="employees">
            <Directory
              key={businessUnit}
              prefill={directoryPrefill}
              onPrefillUsed={() => setDirectoryPrefill(null)}
              openEmployeeId={openEmployeeId}
              onOpenedEmployee={() => setOpenEmployeeId(null)}
            />
          </ProtectedScreen>
        )}

        {/* Attendance - Protected */}
        {screen === 'attendance' && (
          <ProtectedScreen module="attendance">
            <Attendance key={businessUnit} />
          </ProtectedScreen>
        )}

        {/* Assets - Protected */}
        {screen === 'assets' && (
          <ProtectedScreen module="assets">
            <Assets key={businessUnit} />
          </ProtectedScreen>
        )}

        {screen === 'annualAppraisal' && (
          <ProtectedScreen module="annualAppraisal">
            <AnnualAppraisal key={businessUnit} />
          </ProtectedScreen>
        )}

        {screen === 'probation' && (
          <ProtectedScreen module="probation">
            <Probation key={businessUnit} />
          </ProtectedScreen>
        )}

        {/* Administration - Protected */}
        {screen === 'administration' && (
          <ProtectedScreen module="administration">
            <Administration />
          </ProtectedScreen>
        )}

        {/* Communication - Protected */}
        {screen === 'communication' && (
          <ProtectedScreen module="communication">
            <Communication key={businessUnit} />
          </ProtectedScreen>
        )}
        </Suspense>
      </Shell>

      {drawerCand && (
        <Suspense fallback={null}>
        <CandidateDrawer 
          candidate={drawerCand} 
          onClose={() => setDrawerCand(null)} 
          onOpenEval={openEval} 
          onChanged={(updated) => {
            setDrawerCand(updated);
            refreshPipeline();
          }}
          onAddToDirectory={canCreate('employees') ? (candidate) => {
            setDrawerCand(null);
            setDirectoryPrefill({
              full_name: candidate.name || '',
              department: candidate.dept || '',
              designation: candidate.position || '',
              date_of_joining: candidate.joiningDate || '',
              contact_number: candidate.phone || '',
              languages: candidate.languages || [],
            });
            navigate('employees');
          } : undefined}
        />
        </Suspense>
      )}

      {kiosk && (
        <Suspense fallback={null}>
          <ExitInterviewKiosk key={kiosk.interviewId} interviewId={kiosk.interviewId} onClose={closeKiosk} />
        </Suspense>
      )}

      <ToastHost />
      <ConfirmHost />
    </>
  );
}

/**
 * App - Root component with context providers
 */
export default function App() {
  return (
    <AuthProvider>
      <PermissionProvider>
        <BusinessUnitProvider>
          <AppContent />
        </BusinessUnitProvider>
      </PermissionProvider>
    </AuthProvider>
  );
}
