import { useContext } from 'react';
import { PermissionContext } from '../context/PermissionContext';
import { toast } from './ui';
import { Lock, AlertCircle } from 'lucide-react';

/**
 * ProtectedScreen - Wrapper component that checks permission before rendering screen
 * 
 * Usage:
 * <ProtectedScreen module="recruitment">
 *   <AtsScreen />
 * </ProtectedScreen>
 * 
 * Features:
 * - Checks view permission for module
 * - Shows appropriate message if no permission
 * - Prevents unauthorized access
 * - Shows loading state while checking
 */
export function ProtectedScreen({ module, children, action = 'view', fallback = null }) {
  const permissionContext = useContext(PermissionContext);
  
  // If permission context not available, show error
  if (!permissionContext) {
    console.error(`[ProtectedScreen] PermissionContext not available for module: ${module}`);
    return (
      <div className="page-shell">
        <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-center">
          <AlertCircle className="mx-auto mb-3 h-12 w-12 text-red-500" />
          <h2 className="text-lg font-bold text-red-900">Configuration Error</h2>
          <p className="mt-2 text-sm text-red-700">Permission context is not properly initialized.</p>
        </div>
      </div>
    );
  }
  
  const { canView, isLoading, error } = permissionContext;
  
  // Show loading state
  if (isLoading) {
    return (
      <div className="page-shell">
        <div className="py-16 text-center">
          <div className="mb-4 inline-flex h-16 w-16 items-center justify-center rounded-full bg-gold-500/10">
            <div className="border-3 h-12 w-12 animate-spin rounded-full border-slate-200 border-t-gold-500" />
          </div>
          <p className="font-medium text-slate-600">Checking permissions...</p>
        </div>
      </div>
    );
  }
  
  // Check if user has permission
  const hasPermission = canView(module);
  
  if (!hasPermission) {
    // Show custom fallback if provided
    if (fallback) {
      return fallback;
    }
    
    // Show default access denied screen
    return (
      <div className="page-shell">
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-center sm:p-8">
          <Lock className="mx-auto mb-4 h-12 w-12 text-amber-600 sm:h-16 sm:w-16" />
          <h2 className="text-xl font-bold text-amber-900 sm:text-2xl">Access Denied</h2>
          <p className="mt-2 text-sm text-amber-700">
            You don't have permission to access the <strong>{module}</strong> module.
          </p>
          <p className="mt-3 text-xs text-amber-600">
            If you believe you should have access, please contact your administrator.
          </p>
        </div>
      </div>
    );
  }
  
  // User has permission, render children
  return children;
}

/**
 * Alternative: withPermission HOC for class components or functional patterns
 */
export function withPermission(Component, module, action = 'view') {
  return function ProtectedComponent(props) {
    return (
      <ProtectedScreen module={module} action={action}>
        <Component {...props} />
      </ProtectedScreen>
    );
  };
}

/**
 * useProtected Hook - Check if current user has permission for action
 * Usage: 
 * const { canPerform, requirePermission } = useProtected();
 * if (!canPerform('recruitment', 'create')) return <Disabled />;
 */
export function useProtected() {
  const permissionContext = useContext(PermissionContext);
  
  if (!permissionContext) {
    throw new Error('useProtected must be used within PermissionProvider');
  }
  
  const { 
    canView, 
    canCreate, 
    canEdit, 
    canDelete,
    hasPermission 
  } = permissionContext;
  
  const canPerform = (module, action = 'view') => {
    switch (action.toLowerCase()) {
      case 'view':
        return canView(module);
      case 'create':
        return canCreate(module);
      case 'edit':
        return canEdit(module);
      case 'delete':
        return canDelete(module);
      default:
        return hasPermission(module, action);
    }
  };
  
  const requirePermission = (module, action = 'view') => {
    if (!canPerform(module, action)) {
      throw new Error(`Permission denied: ${module}.${action}`);
    }
  };
  
  return {
    canPerform,
    requirePermission,
    canView,
    canCreate,
    canEdit,
    canDelete,
  };
}
