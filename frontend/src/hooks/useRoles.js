/**
 * useRoles Hook - Manage role data and operations for Role Management module
 * 
 * Features:
 * - Fetch all roles from backend
 * - Create new role
 * - Update role permissions
 * - Delete role
 * - Handle loading and error states
 */

import { useState, useCallback, useEffect } from 'react';
import { permissionAPI } from '../services/api';

/**
 * Custom hook for role management
 * 
 * @returns {Object} Role data and mutation functions
 */
export function useRoles() {
  const [roles, setRoles] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [isInitialized, setIsInitialized] = useState(false);

  /**
   * Fetch all roles from API
   */
  const fetchRoles = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const response = await permissionAPI.listRoles();
      
      // Ensure we have an array
      let rolesList = [];
      if (Array.isArray(response)) {
        rolesList = response;
      } else if (response.roles && Array.isArray(response.roles)) {
        rolesList = response.roles;
      }
      
      setRoles(rolesList);
      setIsInitialized(true);
      console.log(`[useRoles] Fetched ${rolesList.length} roles`);
    } catch (err) {
      const errorMsg = err.message || 'Failed to fetch roles';
      setError(errorMsg);
      console.error('[useRoles] Error fetching roles:', err);
      setRoles([]);
      setIsInitialized(true);
    } finally {
      setLoading(false);
    }
  }, []);

  /**
   * Create new role
   */
  const createRole = useCallback(async (roleName, description = '', permissions = null) => {
    try {
      const response = await permissionAPI.createRole(roleName, description, permissions);
      
      // Add new role to list
      if (response && response.role) {
        setRoles(prev => [...prev, response.role]);
        return { success: true, role: response.role };
      }
      
      return { success: false, error: 'Failed to create role' };
    } catch (err) {
      const errorMsg = err.message || 'Failed to create role';
      console.error('[useRoles] Error creating role:', err);
      return { success: false, error: errorMsg };
    }
  }, []);

  /**
   * Get role by name
   */
  const getRoleByName = useCallback((roleName) => {
    return roles.find(r => r.role === roleName);
  }, [roles]);

  /**
   * Get role permissions
   */
  const getRolePermissions = useCallback(async (roleName) => {
    try {
      const response = await permissionAPI.getRolePermissions(roleName);
      return { success: true, permissions: response };
    } catch (err) {
      console.error('[useRoles] Error fetching role permissions:', err);
      return { success: false, error: err.message };
    }
  }, []);

  /**
   * Toggle permission for role
   */
  const togglePermission = useCallback(async (roleName, module, action) => {
    try {
      const response = await permissionAPI.togglePermission(roleName, module, action);
      
      // Update role in list
      setRoles(prev =>
        prev.map(r => 
          r.role === roleName 
            ? { ...r, permissions: response.permissions || r.permissions }
            : r
        )
      );
      
      return { success: true, permissions: response.permissions };
    } catch (err) {
      console.error('[useRoles] Error toggling permission:', err);
      return { success: false, error: err.message };
    }
  }, []);

  /**
   * Update all permissions for role
   */
  const updateRolePermissions = useCallback(async (roleName, permissions) => {
    try {
      const response = await permissionAPI.updateRolePermissions(roleName, permissions);
      
      // Update role in list
      setRoles(prev =>
        prev.map(r => 
          r.role === roleName 
            ? { ...r, permissions: response.permissions || permissions }
            : r
        )
      );
      
      return { success: true, permissions: response.permissions };
    } catch (err) {
      console.error('[useRoles] Error updating permissions:', err);
      return { success: false, error: err.message };
    }
  }, []);

  /**
   * Delete role
   */
  const deleteRole = useCallback(async (roleName, reason = '') => {
    try {
      const response = await permissionAPI.deleteRole(roleName, reason);
      
      // Remove role from list
      setRoles(prev => prev.filter(r => r.role !== roleName));
      
      return { success: true, message: response.message };
    } catch (err) {
      console.error('[useRoles] Error deleting role:', err);
      return { success: false, error: err.message };
    }
  }, []);

  /**
   * Refresh roles list
   */
  const refreshRoles = useCallback(() => {
    fetchRoles();
  }, [fetchRoles]);

  /**
   * Fetch roles on component mount
   */
  useEffect(() => {
    if (!isInitialized) {
      fetchRoles();
    }
  }, [fetchRoles, isInitialized]);

  return {
    roles,
    setRoles,
    loading,
    error,
    isInitialized,
    fetchRoles,
    createRole,
    getRoleByName,
    getRolePermissions,
    togglePermission,
    updateRolePermissions,
    deleteRole,
    refreshRoles,
  };
}
