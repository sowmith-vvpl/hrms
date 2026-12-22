import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { useAuth } from './AuthContext';
import optimizedAPI from '../services/optimizedApi';
import { useOptimizedData } from '../hooks/useOptimizedData';

/**
 * PermissionContext - Manages user permissions and RBAC checks
 * Uses optimizedAPI with caching for sub-200ms local, sub-500ms cloud responses
 * 
 * Features:
 * - Automatic permission caching with 5min TTL
 * - Request deduplication - avoid duplicate permission fetches
 * - Stale-while-revalidate pattern for instant loads
 */
const PermissionContext = createContext(null);

// ✅ EXPORT: Make PermissionContext accessible directly
export { PermissionContext };

/**
 * PermissionProvider - Wraps app with permission context
 * Fetches and caches user permissions
 */
export function PermissionProvider({ children }) {
  const { token, user, isAuthenticated } = useAuth();
  const [allowedModules, setAllowedModules] = useState([]);
  const [error, setError] = useState(null);
  const [hasFetchAttempted, setHasFetchAttempted] = useState(false);

  /**
   * Use optimized hook for permissions fetching
   * - Only fetch if authenticated and token exists
   * - Automatically caches with 5min TTL
   * - Request deduplication prevents duplicate API calls
   * - Instant on cache hit (10-20ms)
   */
  const {
    data: permissions,
    isLoading: permissionsLoading,
    refetch: refreshPermissions,
  } = useOptimizedData(
    'permissions/my',
    () => optimizedAPI.getMyPermissions(),
    {
      enabled: isAuthenticated && !!token,
      staleTime: 5 * 60 * 1000, // 5 min cache
      onSuccess: (data) => {
        console.log('[PermissionContext] Permissions loaded:', data);
        setAllowedModules(data.allowed_modules || []);
        setError(null);
        setHasFetchAttempted(true);
      },
      onError: (err) => {
        const errorMsg = err.message || 'Failed to load permissions';
        setError(errorMsg);
        setHasFetchAttempted(true);
        
        // Log warning but don't crash
        if (err.message?.includes('401')) {
          console.warn('[PermissionContext] Unauthorized - user may need to login again');
        } else {
          console.warn('[PermissionContext] Error:', errorMsg);
        }
      },
    }
  );

  /**
   * Clear permissions on logout or when auth changes
   */
  useEffect(() => {
    if (!isAuthenticated || !token) {
      setAllowedModules([]);
      setError(null);
      setHasFetchAttempted(false);
      console.log('[PermissionContext] Cleared due to logout or token change');
    }
  }, [isAuthenticated, token]);

  /**
   * hasPermission - Check if user has specific permission
   * Instant check from local state (sub-1ms)
   * 
   * @param {string} module - Module name
   * @param {string} action - Action name (view, create, edit, delete)
   * @returns {boolean}
   */
  const hasPermission = useCallback((module, action) => {
    if (!permissions || !permissions.permissions) return false;

    const modulePerms = permissions.permissions[module];
    if (!modulePerms) return false;

    return modulePerms[action] === true;
  }, [permissions]);

  /**
   * hasAnyPermission - Check if user has any of the permissions
   * Instant check (sub-1ms)
   * 
   * @param {Array} permissionsList - Array of [module, action] pairs
   * @returns {boolean}
   */
  const hasAnyPermission = useCallback((permissionsList) => {
    if (!permissions || !permissions.permissions) return false;

    return permissionsList.some(([module, action]) =>
      hasPermission(module, action)
    );
  }, [permissions, hasPermission]);

  /**
   * hasAllPermissions - Check if user has all permissions
   * Instant check (sub-1ms)
   * 
   * @param {Array} permissionsList - Array of [module, action] pairs
   * @returns {boolean}
   */
  const hasAllPermissions = useCallback((permissionsList) => {
    if (!permissions || !permissions.permissions) return false;

    return permissionsList.every(([module, action]) =>
      hasPermission(module, action)
    );
  }, [permissions, hasPermission]);

  /**
   * canView - Check if user can view a module
   * @param {string} module - Module name
   * @returns {boolean}
   */
  const canView = useCallback((module) => {
    return hasPermission(module, 'view');
  }, [hasPermission]);

  /**
   * canCreate - Check if user can create in a module
   * @param {string} module - Module name
   * @returns {boolean}
   */
  const canCreate = useCallback((module) => {
    return hasPermission(module, 'create');
  }, [hasPermission]);

  /**
   * canEdit - Check if user can edit in a module
   * @param {string} module - Module name
   * @returns {boolean}
   */
  const canEdit = useCallback((module) => {
    return hasPermission(module, 'edit');
  }, [hasPermission]);

  /**
   * canDelete - Check if user can delete in a module
   * @param {string} module - Module name
   * @returns {boolean}
   */
  const canDelete = useCallback((module) => {
    return hasPermission(module, 'delete');
  }, [hasPermission]);

  /**
   * getAllowedActionsForModule - Get all allowed actions for a module
   * @param {string} module - Module name
   * @returns {Array} - Array of allowed action names
   */
  const getAllowedActionsForModule = useCallback((module) => {
    if (!permissions || !permissions.permissions || !permissions.permissions[module]) {
      return [];
    }

    const modulePerms = permissions.permissions[module];
    return Object.entries(modulePerms)
      .filter(([_, allowed]) => allowed === true)
      .map(([action, _]) => action);
  }, [permissions]);

  const value = {
    // State
    permissions: permissions?.permissions || null,
    allowedModules,
    // Hold screens until the first permission response. Otherwise a signed-in user
    // briefly sees "no access" and the menu paints the wrong items.
    isLoading: permissionsLoading || (isAuthenticated && !hasFetchAttempted),
    error,
    lastFetch: permissions ? new Date() : null,

    // Methods - Direct checks (instant, sub-1ms)
    hasPermission,
    hasAnyPermission,
    hasAllPermissions,

    // Methods - Convenience checks (instant, sub-1ms)
    canView,
    canCreate,
    canEdit,
    canDelete,
    getAllowedActionsForModule,
    refreshPermissions,
  };

  return (
    <PermissionContext.Provider value={value}>
      {children}
    </PermissionContext.Provider>
  );
}

/**
 * usePermission - Hook to use permission context
 * @throws {Error} If used outside PermissionProvider
 */
export function usePermission() {
  const context = useContext(PermissionContext);

  if (!context) {
    throw new Error('usePermission must be used within PermissionProvider');
  }

  return context;
}

/**
 * withPermission - HOC to protect components with permission checks
 * @param {React.Component} Component - Component to protect
 * @param {string} module - Module name
 * @param {string} action - Action name
 * @returns {React.Component} - Protected component
 */
export function withPermission(Component, module, action) {
  return function ProtectedComponent(props) {
    const { hasPermission } = usePermission();

    if (!hasPermission(module, action)) {
      return (
        <div className="p-8 text-center">
          <div className="text-red-600 font-semibold mb-2">Access Denied</div>
          <p className="text-gray-600">
            You don't have permission to access this {module} {action}
          </p>
        </div>
      );
    }

    return <Component {...props} />;
  };
}
