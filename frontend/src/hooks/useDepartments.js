import { useState, useCallback, useEffect, useRef } from 'react';
import { departmentAPI } from '../services/api';
import { useBusinessUnit } from '../context/BusinessUnitContext';

export function useDepartments() {
  const { active: activeUnit } = useBusinessUnit();
  const [departments, setDepartments] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const includeInactiveRef = useRef(false);
  const hasFetchedRef = useRef(false);

  const fetchDepartments = useCallback(async (includeInactive = false) => {
    includeInactiveRef.current = includeInactive;
    hasFetchedRef.current = true;
    setLoading(true);
    setError(null);
    try {
      const data = await departmentAPI.getAll(includeInactive);
      const list = Array.isArray(data) ? data : [];
      setDepartments(list);
      return { success: true, departments: list };
    } catch (err) {
      const message = err.message || 'Failed to load departments';
      setError(message);
      return { success: false, error: message };
    } finally {
      setLoading(false);
    }
  }, []);

  // Clear stale Ops/Tech lists and refetch when the universe switcher changes
  useEffect(() => {
    setDepartments([]);
    if (!hasFetchedRef.current) return;
    fetchDepartments(includeInactiveRef.current);
  }, [activeUnit, fetchDepartments]);

  const createDepartment = useCallback(async (deptData) => {
    try {
      const result = await departmentAPI.create(deptData);
      if (result?.department) {
        setDepartments((prev) => {
          const exists = prev.some((d) => d.department_id === result.department.department_id);
          return exists ? prev : [...prev, result.department];
        });
      }
      return {
        success: true,
        department: result?.department,
        message: result?.message || 'Department created successfully',
      };
    } catch (err) {
      return { success: false, error: err.message || 'Failed to create department' };
    }
  }, []);

  const updateDepartment = useCallback(async (departmentId, deptData) => {
    try {
      const result = await departmentAPI.update(departmentId, deptData);
      if (result?.department) {
        setDepartments((prev) =>
          prev.map((d) => (d.department_id === departmentId ? result.department : d))
        );
      }
      return {
        success: true,
        department: result?.department,
        message: result?.message || 'Department updated successfully',
      };
    } catch (err) {
      return { success: false, error: err.message || 'Failed to update department' };
    }
  }, []);

  const deactivateDepartment = useCallback(async (departmentId) => {
    try {
      const result = await departmentAPI.deactivate(departmentId);
      setDepartments((prev) =>
        prev.map((d) => (d.department_id === departmentId ? { ...d, is_active: false } : d))
      );
      return { success: true, message: result?.message || 'Department deactivated' };
    } catch (err) {
      return { success: false, error: err.message || 'Failed to deactivate department' };
    }
  }, []);

  const reactivateDepartment = useCallback(async (departmentId) => {
    try {
      const result = await departmentAPI.reactivate(departmentId);
      setDepartments((prev) =>
        prev.map((d) => (d.department_id === departmentId ? { ...d, is_active: true } : d))
      );
      return { success: true, message: result?.message || 'Department reactivated' };
    } catch (err) {
      return { success: false, error: err.message || 'Failed to reactivate department' };
    }
  }, []);

  const deleteDepartment = useCallback(async (departmentId) => {
    try {
      const result = await departmentAPI.delete(departmentId);
      setDepartments((prev) => prev.filter((d) => d.department_id !== departmentId));
      return { success: true, message: result?.message || 'Department deleted successfully' };
    } catch (err) {
      return { success: false, error: err.message || 'Failed to delete department' };
    }
  }, []);

  const searchDepartments = useCallback(async (query) => {
    try {
      const data = await departmentAPI.search(query);
      return { success: true, departments: Array.isArray(data) ? data : [] };
    } catch (err) {
      return { success: false, error: err.message || 'Failed to search departments' };
    }
  }, []);

  return {
    departments,
    setDepartments,
    loading,
    error,
    fetchDepartments,
    createDepartment,
    updateDepartment,
    deactivateDepartment,
    reactivateDepartment,
    deleteDepartment,
    searchDepartments,
  };
}
