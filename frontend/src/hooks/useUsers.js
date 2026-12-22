/**
 * useUsers Hook - Manage user data and operations for Administration module
 * 
 * Features:
 * - Fetch users on component mount
 * - Handle loading and error states
 * - Provide CRUD mutation functions
 * - Manage optimistic updates
 * - Handle authentication errors
 */

import { useState, useCallback, useEffect } from 'react';
import { authAPI } from '../services/api';

/**
 * Custom hook for user management
 * 
 * @returns {Object} User data and mutation functions
 */
export function useUsers() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [isInitialized, setIsInitialized] = useState(false);

  /**
   * Fetch all users from API
   */
  const fetchUsers = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const response = await authAPI.listUsers(true); // Active users only
      
      // Ensure we have an array
      const usersList = response.users || [];
      
      setUsers(usersList);
      setIsInitialized(true);
    } catch (err) {
      console.error('[useUsers] Error fetching users:', err);
      setError(err.message || 'Failed to fetch users');
      setUsers([]);
      setIsInitialized(true);
    } finally {
      setLoading(false);
    }
  }, []);

  /**
   * Add new user (create)
   */
  const addUser = useCallback(async (userData) => {
    try {
      const response = await authAPI.register(userData);
      
      if (response.user_id) {
        // Add new user to list
        setUsers(prev => [...prev, response]);
        return { success: true, user: response };
      }
      
      return { success: false, error: 'Failed to create user' };
    } catch (err) {
      console.error('[useUsers] Error adding user:', err);
      return { success: false, error: err.message };
    }
  }, []);

  /**
   * Update user information
   */
  const updateUser = useCallback(async (userId, updateData) => {
    try {
      const response = await authAPI.updateUser(userId, updateData);
      
      if (response.user_id) {
        // Update user in list
        setUsers(prev =>
          prev.map(u => (u.user_id === userId ? response : u))
        );
        return { success: true, user: response };
      }
      
      return { success: false, error: 'Failed to update user' };
    } catch (err) {
      console.error('[useUsers] Error updating user:', err);
      return { success: false, error: err.message };
    }
  }, []);

  /**
   * Delete user
   */
  const deleteUser = useCallback(async (userId) => {
    try {
      const response = await authAPI.deleteUser(userId);
      
      if (response.user_id || response.message) {
        // Remove user from list (soft delete, so they might still appear if activeOnly=false)
        setUsers(prev => prev.filter(u => u.user_id !== userId));
        return { success: true, message: response.message };
      }
      
      return { success: false, error: 'Failed to delete user' };
    } catch (err) {
      console.error('[useUsers] Error deleting user:', err);
      return { success: false, error: err.message };
    }
  }, []);

  /**
   * Assign role to user
   */
  const assignRole = useCallback(async (userId, role) => {
    try {
      const response = await authAPI.assignRole(userId, role);
      
      if (response.role) {
        // Update user role in list
        setUsers(prev =>
          prev.map(u => (u.user_id === userId ? { ...u, role: response.role } : u))
        );
        return { success: true, user: response };
      }
      
      return { success: false, error: 'Failed to assign role' };
    } catch (err) {
      console.error('[useUsers] Error assigning role:', err);
      return { success: false, error: err.message };
    }
  }, []);

  /**
   * Deactivate user
   */
  const deactivateUser = useCallback(async (userId) => {
    try {
      const response = await authAPI.deactivateUser(userId);
      
      // Remove from active users list (or update status)
      setUsers(prev => prev.filter(u => u.user_id !== userId));
      
      return { success: true, message: response.message };
    } catch (err) {
      console.error('[useUsers] Error deactivating user:', err);
      return { success: false, error: err.message };
    }
  }, []);

  /**
   * Refresh users list
   */
  const refreshUsers = useCallback(() => {
    fetchUsers();
  }, [fetchUsers]);

  /**
   * Fetch users on component mount
   */
  useEffect(() => {
    if (!isInitialized) {
      fetchUsers();
    }
  }, [fetchUsers, isInitialized]);

  return {
    users,
    loading,
    error,
    isInitialized,
    addUser,
    updateUser,
    deleteUser,
    assignRole,
    deactivateUser,
    refreshUsers,
  };
}
