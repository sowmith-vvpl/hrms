import { useState, useMemo, Fragment, useEffect } from 'react';
import { Footer } from '../components/Footer';
import './Administration.css';
import {
  Users,
  Plus,
  Trash2,
  Eye,
  Edit2,
  Lock,
  Unlock,
  Search,
  Shield,
  AlertCircle,
  CheckCircle2,
  Clock,
  UserCheck,
  UserX,
  Settings,
  FileText,
  History,
  Building2,
  Check,
  X,
  Loader,
  Zap,
} from 'lucide-react';
import { confirmDialog, toast } from '../components/ui';
import { permissionAPI, authAPI, teamAPI } from '../services/api';
import { useUsers } from '../hooks/useUsers';
import { useRoles } from '../hooks/useRoles';
import { useDepartments } from '../hooks/useDepartments';
import { SPECIAL_MODULES, isSpecialModule, specialBlock } from '../data/specialPermissions';
import { usePermission } from '../context/PermissionContext';
import { TeamManagement } from './TeamManagement';
import { AuditLogsPanel } from '../components/AuditLogsPanel';

/**
 * ⚠️ IMPORTANT: ALL MOCK DATA HAS BEEN PERMANENTLY DELETED
 * This module now REQUIRES backend API endpoints to function.
 * 
 * Before using this module, ensure these endpoints exist:
 * - GET /api/auth/users (list staff)
 * - POST /api/auth/register (add staff)
 * - PUT /api/auth/users/{id} (edit staff)
 * - DELETE /api/auth/users/{id} (delete staff)
 * - POST /api/auth/users/{id}/role (assign role)
 */

// ✅ MOCK DATA PERMANENTLY DELETED - everything here comes from the backend

const ADMIN_TABS = [
  { id: 'staff', label: 'Staff & Access Control', icon: Users },
  { id: 'roles', label: 'Role Management', icon: Shield },
  { id: 'permissions', label: 'Role Permissions', icon: Zap },
  { id: 'teams', label: 'Team Management', icon: Building2 },
  { id: 'audit', label: 'Audit Logs', icon: History },
];

const PERMISSIONS_LIST = [
  { id: 'admin', name: 'Full Admin Access', description: 'Complete system control' },
  { id: 'user_management', name: 'User Management', description: 'Create, edit, and manage employees' },
  { id: 'audit_view', name: 'Audit Logs Access', description: 'View system audit trail' },
  { id: 'report_access', name: 'Report Access', description: 'View and download reports' },
  { id: 'salary_access', name: 'Salary Data Access', description: 'View sensitive salary information' },
  { id: 'policy_config', name: 'Policy Configuration', description: 'Create and modify policies' },
  { id: 'team_management', name: 'Team Management', description: 'Manage team members' },
];

// Module permissions matrix - all 8 modules with CRUD operations
const MODULES = [
  { key: 'dashboard', name: 'Executive Dashboard' },
  { key: 'recruitment', name: 'Recruitment & Walk-Ins' },
  { key: 'evaluation', name: 'Interview Evaluation' },
  { key: 'reports', name: 'Daily HR Reports' },
  { key: 'employees', name: 'Employee Directory' },
  { key: 'attendance', name: 'Attendance & Leave' },
  { key: 'assets', name: 'Assets & Exit Clearance' },
  { key: 'communication', name: 'Communication & Onboarding' },
  { key: 'administration', name: 'System Administration' },
  { key: 'organizationTree', name: 'Organization Tree' },
  { key: 'auditLogs', name: 'Audit Logs', ops: ['view'] },
  { key: 'annualAppraisal', name: 'Annual Appraisal', ops: ['view'] },
  { key: 'probation', name: 'Probation & Onboarding', ops: ['view'] },
];

const OPERATIONS = ['view', 'create', 'edit', 'delete'];

// Initialize role permissions matrix
const initializeRolePermissions = (roles) => {
  const permissions = {};
  roles.forEach(role => {
    permissions[role.name] = {};
    MODULES.forEach(module => {
      permissions[role.name][module.key] = {};
      OPERATIONS.forEach(op => {
        permissions[role.name][module.key][op] = false;
      });
    });
  });
  return permissions;
};

export function Administration() {
  const [activeTab, setActiveTab] = useState('staff');
  const [searchQuery, setSearchQuery] = useState('');
  const [showAddStaffModal, setShowAddStaffModal] = useState(false);
  const [showEditStaffModal, setShowEditStaffModal] = useState(false);
  const [showAddRoleModal, setShowAddRoleModal] = useState(false);
  const [showViewRoleModal, setShowViewRoleModal] = useState(false);
  const [loading, setLoading] = useState(false);
  
  // Role Permissions state - will be populated from API
  const [rolePermissions, setRolePermissions] = useState({});
  const [savingCell, setSavingCell] = useState(null);
  const [saveStatus, setSaveStatus] = useState(null);
  const [selectedModule, setSelectedModule] = useState('');
  
  // Role deletion state
  const [showDeleteRoleModal, setShowDeleteRoleModal] = useState(false);
  const [roleToDelete, setRoleToDelete] = useState(null);
  const [deletionReason, setDeletionReason] = useState('');

  // Form states
  const [staffForm, setStaffForm] = useState({
    name: '',
    email: '',
    password: '',
    employee_id: '',
    role: '',
    department: '',
    permissions: [],
  });

  const [editingStaff, setEditingStaff] = useState(null);
  const [selectedRole, setSelectedRole] = useState(null);
  const [selectedRoleForPermissions, setSelectedRoleForPermissions] = useState('');

  // ===== NEW: Password Reset States =====
  const [showPasswordReset, setShowPasswordReset] = useState(false);
  const [resetPasswordForm, setResetPasswordForm] = useState({
    newPassword: '',
    confirmPassword: '',
  });
  const [resetPasswordLoading, setResetPasswordLoading] = useState(false);
  const [showResetPasswordField, setShowResetPasswordField] = useState(false);
  const [showConfirmPasswordField, setShowConfirmPasswordField] = useState(false);

  const [roleForm, setRoleForm] = useState({
    name: '',
    description: '',
    permissions: [],
  });

  // ✅ CONNECT TO REAL API - Replace mock data with actual user data
  const { users, loading: usersLoading, error: usersError, addUser, updateUser, deleteUser, assignRole: assignUserRole, refreshUsers } = useUsers();

  // ✅ CONNECT TO REAL API - Load roles
  const { roles, setRoles, loading: rolesLoading, error: rolesError, createRole, deleteRole: deleteRoleAPI, togglePermission, refreshRoles } = useRoles();

  const { departments, fetchDepartments } = useDepartments();
  useEffect(() => {
    fetchDepartments(false);
  }, [fetchDepartments]);

  const { hasPermission } = usePermission();
  const canViewAudit = hasPermission('auditLogs', 'view');
  const visibleTabs = useMemo(
    () => ADMIN_TABS.filter((tab) => tab.id !== 'audit' || canViewAudit),
    [canViewAudit]
  );
  useEffect(() => {
    if (activeTab === 'audit' && !canViewAudit) setActiveTab('staff');
  }, [activeTab, canViewAudit]);

  // Active departments, plus the edited member's saved value if it is not in the list (legacy free text)
  const departmentOptions = useMemo(() => {
    const names = (departments || [])
      .filter((d) => d.is_active !== false)
      .map((d) => d.department_name)
      .filter(Boolean);
    const saved = editingStaff?.department || '';
    const legacy = saved.trim() && !names.includes(saved) ? saved : null;
    return { names, legacy };
  }, [departments, editingStaff]);

  // ✅ FILTER REAL USERS BY SEARCH QUERY
  const filteredStaff = useMemo(
    () => {
      if (!users || users.length === 0) return [];
      
      return users.filter(user => {
        if (!searchQuery) return true;
        const query = searchQuery.toLowerCase();
        return (
          (user.full_name && user.full_name.toLowerCase().includes(query)) ||
          (user.email && user.email.toLowerCase().includes(query)) ||
          (user.username && user.username.toLowerCase().includes(query)) ||
          (user.employee_id && user.employee_id.toLowerCase().includes(query))
        );
      });
    },
    [users, searchQuery],
  );

  // ✅ ADD NEW STAFF MEMBER - Call API
  const handleAddStaff = async (e) => {
    e.preventDefault();
    if (!staffForm.name || !staffForm.email || !staffForm.password || !staffForm.employee_id?.trim()) {
      toast('Please fill in name, employee ID, email, and password fields', 'error');
      return;
    }

    // Validate email is not already in the users list
    if (users && users.some(u => u.email === staffForm.email)) {
      toast(`Email ${staffForm.email} is already in use. Please use a different email.`, 'error');
      return;
    }

    // Validate username (email prefix) is not already in use
    const proposedUsername = staffForm.email.split('@')[0];
    if (users && users.some(u => u.username === proposedUsername)) {
      toast(`Username ${proposedUsername} is already taken. Try a different email prefix.`, 'error');
      return;
    }

    const empId = staffForm.employee_id.trim();
    if (users && users.some(u => (u.employee_id || '').toLowerCase() === empId.toLowerCase())) {
      toast(`Employee ID ${empId} is already in use.`, 'error');
      return;
    }

    setLoading(true);
    try {
      const addUserData = {
        username: staffForm.email.split('@')[0] || staffForm.email,
        email: staffForm.email,
        password: staffForm.password,
        full_name: staffForm.name,
        employee_id: empId,
      };
      
      // Only include department if user entered a value
      if (staffForm.department && staffForm.department.trim()) {
        addUserData.department = staffForm.department;
      }
      
      // Call API to add staff member
      const result = await addUser(addUserData);

      if (result.success) {
        toast(`${staffForm.name} has been added successfully`, 'success');
        setShowAddStaffModal(false);
        setStaffForm({ name: '', email: '', password: '', employee_id: '', role: '', department: '', permissions: [] });
        
        // Assign role if provided
        if (staffForm.role && result.user.user_id) {
          await assignUserRole(result.user.user_id, staffForm.role);
        }
      } else {
        // Check for specific conflict error
        if (result.error && result.error.includes('already exists')) {
          toast(`Error: This email, username, or employee ID is already in use.`, 'error');
        } else {
          toast(`Error: ${result.error}`, 'error');
        }
      }
    } catch (error) {
      console.error('Error adding staff:', error);
      toast(error.message || 'Failed to add staff member', 'error');
    } finally {
      setLoading(false);
    }
  };

  // ✅ EDIT STAFF MEMBER - Load data into form
  const handleEditStaff = (staff) => {
    setEditingStaff(staff);
    setStaffForm({
      name: staff.full_name || '',
      email: staff.email || '',
      employee_id: staff.employee_id || '',
      role: staff.role || '',
      department: staff.department || '',
      permissions: [],
    });
    setShowEditStaffModal(true);
  };

  // ✅ UPDATE STAFF MEMBER - Call API
  const handleUpdateStaff = async (e) => {
    e.preventDefault();
    if (!editingStaff || !staffForm.email) {
      toast('Missing required information', 'error');
      return;
    }

    setLoading(true);
    try {
      // ✅ FIX: Only send department if it has a value (not empty string)
      const updateData = {
        full_name: staffForm.name,
        email: staffForm.email,
        employee_id: staffForm.employee_id?.trim() || '',
      };
      
      // Only include department if user entered a value
      if (staffForm.department && staffForm.department.trim()) {
        updateData.department = staffForm.department;
      }
      
      const result = await updateUser(editingStaff.user_id, updateData);

      if (result.success) {
        toast(`${staffForm.name} updated successfully`, 'success');
        setShowEditStaffModal(false);
        setEditingStaff(null);
        setStaffForm({ name: '', email: '', password: '', employee_id: '', role: '', department: '', permissions: [] });
        
        // Update role if changed
        if (staffForm.role && staffForm.role !== editingStaff.role) {
          await assignUserRole(editingStaff.user_id, staffForm.role);
        }
      } else {
        toast(`Error: ${result.error}`, 'error');
      }
    } catch (error) {
      console.error('Error updating staff:', error);
      toast(error.message || 'Failed to update staff member', 'error');
    } finally {
      setLoading(false);
    }
  };

  // ===== NEW: PASSWORD RESET BY ADMIN =====
  const handleResetPassword = async (e) => {
    e.preventDefault();
    
    // Validation
    if (!resetPasswordForm.newPassword.trim()) {
      toast('New password is required', 'error');
      return;
    }
    if (!resetPasswordForm.confirmPassword.trim()) {
      toast('Please confirm the new password', 'error');
      return;
    }
    if (resetPasswordForm.newPassword !== resetPasswordForm.confirmPassword) {
      toast('Passwords do not match', 'error');
      return;
    }
    if (resetPasswordForm.newPassword.length < 6) {
      toast('Password must be at least 6 characters', 'error');
      return;
    }

    setResetPasswordLoading(true);
    try {
      await authAPI.resetPassword(editingStaff.user_id, resetPasswordForm.newPassword);

      toast(`Password reset successfully for ${editingStaff.full_name}`, 'success');
      setShowPasswordReset(false);
      setResetPasswordForm({ newPassword: '', confirmPassword: '' });
      setShowResetPasswordField(false);
      setShowConfirmPasswordField(false);
    } catch (error) {
      console.error('Error resetting password:', error);
      toast(`Error: ${error.message || 'Failed to reset password'}`, 'error');
    } finally {
      setResetPasswordLoading(false);
    }
  };

  // ✅ DEACTIVATE STAFF MEMBER (Soft Delete) - Call API
  const handleDeactivateStaff = async (staff) => {
    setLoading(true);
    try {
      const result = await deleteUser(staff.user_id);
      
      if (result.success) {
        toast(`${staff.full_name || staff.username} has been deactivated`, 'success');
        refreshUsers(); // Refresh the list
      } else {
        toast(`Error: ${result.error}`, 'error');
      }
    } catch (error) {
      console.error('Error deactivating staff:', error);
      toast(error.message || 'Failed to deactivate staff member', 'error');
    } finally {
      setLoading(false);
    }
  };

  // ✅ HARD DELETE STAFF MEMBER - Permanently remove from database
  const handleHardDeleteStaff = async (staff) => {
    const name = staff.full_name || staff.username;
    const confirmed = await confirmDialog({
      title: `Permanently delete ${name}?`,
      message: `WARNING: This will permanently delete ${name} from the system.\n\nThis action cannot be undone.`,
      confirmLabel: 'Delete',
      cancelLabel: 'Cancel',
      tone: 'danger',
    });

    if (!confirmed) return;
    
    setLoading(true);
    try {
      await authAPI.hardDeleteUser(staff.user_id);
      toast(`${staff.full_name || staff.username} has been permanently deleted`, 'success');
      refreshUsers();
    } catch (error) {
      console.error('Error permanently deleting staff:', error);
      toast(error.message || 'Failed to permanently delete staff member', 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleAddRole = async (e) => {
    e.preventDefault();
    if (!roleForm.name) {
      toast('Please enter a role name', 'error');
      return;
    }
    setLoading(true);
    try {
      // Use useRoles hook to create role
      const result = await createRole(roleForm.name, roleForm.description || '');
      
      if (result.success) {
        toast(`Role "${roleForm.name}" created successfully${roleForm.name.toLowerCase().includes('admin') ? ' with auto-granted admin permissions' : ''}`, 'success');
        setShowAddRoleModal(false);
        setRoleForm({ name: '', description: '', permissions: [] });
        refreshRoles();
      } else {
        toast(`Error: ${result.error}`, 'error');
      }
    } catch (error) {
      console.error('Error creating role:', error);
      toast(error.message || 'Failed to create role. Please try again.', 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteRole = async (role) => {
    setRoleToDelete(role);
    setDeletionReason('');
    setShowDeleteRoleModal(true);
  };

  const confirmDeleteRole = async () => {
    if (!roleToDelete) {
      toast('No role selected for deletion', 'error');
      return;
    }

    setLoading(true);
    try {
      // Use useRoles hook to delete role
      const result = await deleteRoleAPI(roleToDelete.role, deletionReason || 'No reason provided');
      
      if (result.success) {
        toast(`Role "${roleToDelete.role}" deleted successfully`, 'success');
        setShowDeleteRoleModal(false);
        setRoleToDelete(null);
        setDeletionReason('');
        refreshRoles();
      } else {
        toast(`Error: ${result.error}`, 'error');
      }
    } catch (error) {
      console.error('Error deleting role:', error);
      toast(error.message || 'Failed to delete role. Please try again.', 'error');
    } finally {
      setLoading(false);
    }
  };

  const togglePermissionInArray = (permId, permissions) => {
    if (permissions.includes(permId)) {
      return permissions.filter((p) => p !== permId);
    } else {
      return [...permissions, permId];
    }
  };

  // Handle role selection for permissions tab
  const handleSelectRoleForPermissions = (roleName) => {
    setSelectedRoleForPermissions(roleName);
    // Auto-select first accessible module (with view permission)
    const accessibleModules = getAccessibleModules(roleName);
    if (accessibleModules.length > 0) {
      setSelectedModule(accessibleModules[0]);
    } else {
      setSelectedModule(''); // No accessible modules
    }
  };

  // Handle individual permission toggle - REAL API CALL
  const handlePermissionToggle = async (roleName, moduleKey, operation) => {
    try {
      const cellKey = `${roleName}-${moduleKey}-${operation}`;
      setSavingCell(cellKey);

      // Get current value from the actual roles data
      const role = roles.find(r => r.role === roleName);
      if (!role || !role.permissions) {
        setSaveStatus({ type: 'error', message: 'Error: Permission data not found' });
        setTimeout(() => setSaveStatus(null), 3000);
        setSavingCell(null);
        return false;
      }

      // A module missing from the role (e.g. added after the role was created) counts as all-off
      const currentValue = role.permissions[moduleKey]?.[operation] ?? false;
      const newValue = !currentValue;

      // Call the API endpoint to toggle permission with the new value
      const result = await permissionAPI.togglePermission(roleName, moduleKey, operation, newValue);

      if (result && result.success) {
        // Update local state IMMEDIATELY (like ncd-vite does)
        const updatedRoles = roles.map(r => {
          if (r.role === roleName) {
            return {
              ...r,
              permissions: {
                ...r.permissions,
                [moduleKey]: {
                  ...(isSpecialModule(moduleKey)
                    ? specialBlock(moduleKey, false)
                    : { view: false, create: false, edit: false, delete: false }),
                  ...r.permissions[moduleKey],
                  [operation]: newValue
                }
              }
            };
          }
          return r;
        });
        setRoles(updatedRoles);

        // Show success message
        setSaveStatus({
          type: 'success',
          message: `${roleName}: ${moduleKey} ${operation} permission ${newValue ? 'granted' : 'revoked'}`
        });
        
        // Auto-hide message
        setTimeout(() => setSaveStatus(null), 3000);
      } else {
        // Show error message
        setSaveStatus({
          type: 'error',
          message: `Error: ${result?.error || 'Failed to update permission'}`
        });
        setTimeout(() => setSaveStatus(null), 3000);
      }

      return true;
    } catch (error) {
      console.error('Error toggling permission:', error);
      setSaveStatus({
        type: 'error',
        message: `Error: ${error.message}`
      });
      setTimeout(() => setSaveStatus(null), 3000);
      return false;
    } finally {
      setSavingCell(null);
    }
  };

  // Revoke all permissions for a role - REAL API CALL
  const handleRevokeAllPermissions = async (roleName) => {
    try {
      const role = roles.find(r => r.role === roleName);
      if (!role || !role.permissions) {
        setSaveStatus({ type: 'error', message: 'Error: Role not found' });
        setTimeout(() => setSaveStatus(null), 3000);
        return false;
      }

      // Create permissions object with all false
      const noPermissions = {};
      new Set([...Object.keys(role.permissions), ...MODULES.map(m => m.key), ...Object.keys(SPECIAL_MODULES)]).forEach(module => {
        if (isSpecialModule(module)) {
          noPermissions[module] = specialBlock(module, false);
          return;
        }
        noPermissions[module] = {
          view: false,
          create: false,
          edit: false,
          delete: false
        };
      });

      // Send to backend
      const result = await permissionAPI.updateRolePermissions(roleName, noPermissions);

      if (result && result.success) {
        // Update local state IMMEDIATELY
        const updatedRoles = roles.map(r => {
          if (r.role === roleName) {
            return { ...r, permissions: noPermissions };
          }
          return r;
        });
        setRoles(updatedRoles);

        setSaveStatus({
          type: 'success',
          message: `All permissions revoked from ${roleName}`
        });
        setTimeout(() => setSaveStatus(null), 3000);
      } else {
        setSaveStatus({
          type: 'error',
          message: `Error: ${result?.error || 'Failed to revoke permissions'}`
        });
        setTimeout(() => setSaveStatus(null), 3000);
      }

      return true;
    } catch (error) {
      console.error('Error revoking all:', error);
      setSaveStatus({
        type: 'error',
        message: `Error: ${error.message}`
      });
      setTimeout(() => setSaveStatus(null), 3000);
      return false;
    }
  };

  // Grant all permissions for a role - REAL API CALL
  const handleGrantAllPermissions = async (roleName) => {
    try {
      const role = roles.find(r => r.role === roleName);
      if (!role || !role.permissions) {
        setSaveStatus({ type: 'error', message: 'Error: Role not found' });
        setTimeout(() => setSaveStatus(null), 3000);
        return false;
      }

      // Create permissions object with all true (only the operations a module supports)
      const allPermissions = {};
      new Set([...Object.keys(role.permissions), ...MODULES.map(m => m.key), ...Object.keys(SPECIAL_MODULES)]).forEach(module => {
        if (isSpecialModule(module)) {
          allPermissions[module] = specialBlock(module, true);
          return;
        }
        const ops = MODULES.find(m => m.key === module)?.ops || OPERATIONS;
        allPermissions[module] = {
          view: ops.includes('view'),
          create: ops.includes('create'),
          edit: ops.includes('edit'),
          delete: ops.includes('delete')
        };
      });

      // Send to backend
      const result = await permissionAPI.updateRolePermissions(roleName, allPermissions);

      if (result && result.success) {
        // Update local state IMMEDIATELY
        const updatedRoles = roles.map(r => {
          if (r.role === roleName) {
            return { ...r, permissions: allPermissions };
          }
          return r;
        });
        setRoles(updatedRoles);

        setSaveStatus({
          type: 'success',
          message: `All permissions granted to ${roleName}`
        });
        setTimeout(() => setSaveStatus(null), 3000);
      } else {
        setSaveStatus({
          type: 'error',
          message: `Error: ${result?.error || 'Failed to grant permissions'}`
        });
        setTimeout(() => setSaveStatus(null), 3000);
      }

      return true;
    } catch (error) {
      console.error('Error granting all:', error);
      setSaveStatus({
        type: 'error',
        message: `Error: ${error.message}`
      });
      setTimeout(() => setSaveStatus(null), 3000);
      return false;
    }
  };

  // Helper: Get module display name
  const getModuleDisplayName = (module) => {
    const names = {
      dashboard: 'Executive Dashboard',
      recruitment: 'Recruitment & Walk-Ins',
      evaluation: 'Interview Evaluation',
      reports: 'Daily HR Reports',
      employees: 'Employee Directory',
      attendance: 'Attendance & Leave',
      assets: 'Assets & Exit Clearance',
      communication: 'Communication & Onboarding',
      administration: 'System Administration',
      organizationTree: 'Organization Tree',
      auditLogs: 'Audit Logs',
      annualAppraisal: 'Annual Appraisal',
      probation: 'Probation & Onboarding'
    };
    return names[module] || module.charAt(0).toUpperCase() + module.slice(1);
  };

  // Helper: Get permission count for a role
  const getPermissionCount = (roleName) => {
    const role = roles.find(r => r.role === roleName);
    if (!role || !role.permissions) return { granted: 0, total: 0 };
    
    let granted = 0;
    let total = 0;
    
    Object.values(role.permissions).forEach(module => {
      Object.values(module).forEach(permission => {
        total++;
        if (permission) granted++;
      });
    });
    
    return { granted, total };
  };

  // Helper: Get only modules where the role has view permission
  const getAccessibleModules = (roleName) => {
    const role = roles.find(r => r.role === roleName);
    if (!role || !role.permissions) return [];
    
    return Object.keys(role.permissions).filter(module => {
      const hasViewPermission = role.permissions[module]?.view ?? false;
      return hasViewPermission;
    });
  };

  return (
    <Fragment>
      <div className="page-shell space-y-6">
        {/* Page Header */}
        <div className="animate-fade-up">
          <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-600">Administration & Access Control</p>
          <h1 className="mt-1 font-display text-2xl font-semibold text-navy-900 sm:text-3xl md:text-4xl">
            System Administration
          </h1>
          <div className="title-rule" />
          <p className="mt-3 max-w-3xl text-sm text-slate-500">
            Manage staff access, roles, permissions, and system-wide policies. All changes are logged and auditable.
          </p>
        </div>

        {/* Tab Navigation */}
        <div className="tab-rail animate-fade-up">
          {visibleTabs.map((tab) => {
            const TabIcon = tab.icon;
            const isActive = activeTab === tab.id;
            const shortLabel = tab.label.split(' ')[0];
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex shrink-0 items-center gap-2 whitespace-nowrap border-b-2 px-3 py-3 text-xs font-semibold transition-all sm:px-5 sm:text-[13.5px] ${
                  isActive
                    ? 'border-gold-500 text-gold-600'
                    : 'border-transparent text-slate-500 hover:text-navy-900'
                }`}
              >
                <TabIcon className={`h-4 w-4 shrink-0 ${isActive ? 'text-gold-500' : 'text-slate-400'}`} />
                <span className="sm:hidden">{shortLabel}</span>
                <span className="hidden sm:inline">{tab.label}</span>
              </button>
            );
          })}
        </div>

        {/* STAFF & ACCESS CONTROL TAB */}
        {activeTab === 'staff' && (
          <div className="space-y-6">
            {/* Staff Controls */}
            <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between animate-fade-up">
              <div className="relative flex-1 md:max-w-xs">
                <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  placeholder="Search staff by name, email, or role..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="input-base w-full pl-9"
                />
              </div>
              <button
                onClick={() => {
                  setShowAddStaffModal(true);
                  setStaffForm({ name: '', email: '', password: '', employee_id: '', role: '', department: '', permissions: [] });
                }}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-gold-500 px-4 py-2 text-[12.5px] font-semibold text-white transition-all hover:bg-gold-600 sm:w-auto"
              >
                <Plus className="h-4 w-4" />
                Add Staff Member
              </button>
            </div>

            {/* API Connection Status */}
            {usersError && (
              <div className="rounded-lg border-2 border-dashed border-rose-300 bg-rose-50 p-6 animate-fade-up">
                <div className="flex items-start gap-4">
                  <AlertCircle className="h-6 w-6 flex-shrink-0 text-rose-600 mt-1" />
                  <div>
                    <h3 className="font-semibold text-rose-900 mb-2">⚠️ Connection Error</h3>
                    <p className="text-sm text-rose-800 mb-2">
                      Failed to load staff members from the database.
                    </p>
                    <p className="text-xs text-rose-700">
                      Error: {usersError}
                    </p>
                  </div>
                </div>
              </div>
            )}

            {/* Loading State */}
            {usersLoading && !usersError && (
              <div className="rounded-lg border border-line bg-slate-50 p-12 text-center">
                <Loader className="mx-auto h-8 w-8 text-gold-500 mb-3 animate-spin" />
                <p className="text-sm font-medium text-slate-600">Loading staff members...</p>
              </div>
            )}

            {/* Staff Grid */}
            {!usersLoading && !usersError && (
              <div className="grid grid-cols-1 gap-4 animate-fade-up md:grid-cols-2">
              {/* No staff members empty state */}
              {filteredStaff.length === 0 && (
                <div className="col-span-full rounded-lg border border-line bg-slate-50 p-12 text-center">
                  <Users className="mx-auto h-12 w-12 text-slate-300 mb-3" />
                  <p className="text-sm font-medium text-slate-600 mb-2">No Staff Members</p>
                  <p className="text-xs text-slate-500 mb-4">
                    Click "Add Staff Member" to create the first staff record.
                  </p>
                  <button
                    onClick={() => {
                      setShowAddStaffModal(true);
                      setStaffForm({ name: '', email: '', password: '', employee_id: '', role: '', department: '', permissions: [] });
                    }}
                    className="inline-flex items-center gap-2 rounded-lg bg-gold-500 px-3 py-2 text-xs font-medium text-white hover:bg-gold-600 transition-all"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Add Staff Member
                  </button>
                </div>
              )}

              {/* Staff Grid will render here when API is connected */}
              {filteredStaff.map((staff, idx) => (
                <div
                  key={staff.user_id}
                  className="card animate-fade-up p-5"
                  style={{ animationDelay: `${idx * 40}ms` }}
                >
                  <div className="flex items-start justify-between mb-4">
                    <div className="flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-gradient-to-br from-gold-400 to-gold-600 text-xs font-bold text-navy-900">
                        {(staff.full_name || staff.username || 'U')
                          .split(' ')
                          .map((w) => w[0])
                          .slice(0, 2)
                          .join('')
                          .toUpperCase()}
                      </div>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-bold text-navy-900">{staff.full_name || staff.username}</p>
                        <p className="text-xs text-slate-500">{staff.role || 'HR Executive'}</p>
                        <p className="mt-0.5 font-mono text-[10px] text-slate-400">
                          Emp ID: {staff.employee_id || 'Not set'}
                        </p>
                      </div>
                    </div>
                    <span
                      className={`badge text-[10px] ${
                        staff.is_active
                          ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200'
                          : 'bg-slate-50 text-slate-600 ring-1 ring-slate-200'
                      }`}
                    >
                      {staff.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </div>

                  <div className="space-y-1.5 border-t border-line py-3.5 text-[11px] text-slate-500">
                    <p className="flex items-center gap-2">
                      <FileText className="h-3.5 w-3.5" /> {staff.email}
                    </p>
                    <p className="flex items-center gap-2">
                      <Clock className="h-3.5 w-3.5" /> Last active: {staff.last_login ? new Date(staff.last_login).toLocaleDateString() : 'Never'}
                    </p>
                  </div>

                  <div className="mt-4 flex flex-wrap gap-2">
                    <button
                      onClick={() => handleEditStaff(staff)}
                      className="flex min-w-[5.5rem] flex-1 items-center justify-center gap-2 rounded-lg border border-line px-3 py-2 text-[11px] font-medium text-slate-600 transition-all hover:bg-slate-50"
                    >
                      <Edit2 className="h-3.5 w-3.5" />
                      Edit
                    </button>
                    <button
                      onClick={() => handleDeactivateStaff(staff)}
                      disabled={!staff.is_active}
                      className="flex min-w-[5.5rem] flex-1 items-center justify-center gap-2 rounded-lg border border-amber-200/50 px-3 py-2 text-[11px] font-medium text-amber-600 transition-all hover:bg-amber-50/50 disabled:opacity-50"
                      title="Deactivate user (keep data, mark inactive)"
                    >
                      <Lock className="h-3.5 w-3.5" />
                      Deactivate
                    </button>
                    <button
                      onClick={() => handleHardDeleteStaff(staff)}
                      className="flex min-w-[5.5rem] flex-1 items-center justify-center gap-2 rounded-lg border border-rose-200/50 px-3 py-2 text-[11px] font-medium text-rose-600 transition-all hover:bg-rose-50/50"
                      title="Permanently delete user (cannot undo)"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete
                    </button>
                  </div>
                </div>
              ))}
            </div>
            )}
          </div>
        )}

        {/* ROLE MANAGEMENT TAB */}
        {activeTab === 'roles' && (
          <div className="space-y-6">
            {/* Role Controls */}
            <div className="flex animate-fade-up justify-stretch sm:justify-end">
              <button
                onClick={() => {
                  setRoleForm({ name: '', description: '', permissions: [] });
                  setShowAddRoleModal(true);
                }}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-gold-500 px-4 py-2 text-[12.5px] font-semibold text-white transition-all hover:bg-gold-600 sm:w-auto"
              >
                <Plus className="h-4 w-4" />
                Create New Role
              </button>
            </div>

            {/* Loading State */}
            {rolesLoading && (
              <div className="col-span-full rounded-lg border border-line bg-slate-50 p-12 text-center animate-fade-up">
                <Loader className="mx-auto h-8 w-8 text-slate-400 animate-spin mb-3" />
                <p className="text-sm font-medium text-slate-600">Loading roles...</p>
              </div>
            )}

            {/* Error State */}
            {rolesError && (
              <div className="col-span-full rounded-lg border border-rose-200 bg-rose-50 p-4 animate-fade-up">
                <div className="flex items-start gap-3">
                  <AlertCircle className="h-5 w-5 text-rose-600 flex-shrink-0 mt-0.5" />
                  <div>
                    <p className="text-sm font-medium text-rose-900">Failed to load roles</p>
                    <p className="text-xs text-rose-700 mt-1">{rolesError}</p>
                  </div>
                </div>
              </div>
            )}

            {/* Roles Grid */}
            {!rolesLoading && roles && roles.length > 0 ? (
              <div className="grid grid-cols-1 gap-4 animate-fade-up md:grid-cols-2 lg:grid-cols-3">
                {roles.map((role, idx) => {
                  // Count users with this role
                  const userCount = users ? users.filter(u => u.role === role.role).length : 0;
                  // Count permissions (placeholder - will get from API)
                  const permissionCount = role.permissions ? Object.values(role.permissions).flat().filter(p => p).length : 0;
                  
                  return (
                    <div
                      key={role.role_id || role.id || idx}
                      className="card animate-fade-up hover:shadow-card transition-all"
                      style={{ animationDelay: `${idx * 30}ms` }}
                    >
                      <div className="p-5">
                        <div className="flex items-start justify-between gap-3 mb-3">
                          <div className="flex-1">
                            <h3 className="text-sm font-bold text-navy-900">{role.role}</h3>
                            {role.description && (
                              <p className="text-xs text-slate-500 mt-1 line-clamp-2">{role.description}</p>
                            )}
                          </div>
                          <Shield className="h-5 w-5 text-gold-500 flex-shrink-0" />
                        </div>

                        {/* Role Stats */}
                        <div className="grid grid-cols-2 gap-3 mb-4 p-3 rounded-lg bg-slate-50">
                          <div>
                            <p className="text-[10px] text-slate-500 font-medium">Users</p>
                            <p className="text-lg font-bold text-navy-900">{userCount}</p>
                          </div>
                          <div>
                            <p className="text-[10px] text-slate-500 font-medium">Permissions</p>
                            <p className="text-lg font-bold text-gold-500">{permissionCount}</p>
                          </div>
                        </div>

                        {/* Actions */}
                        <div className="flex gap-2">
                          <button
                            onClick={() => {
                              setSelectedRole(role);
                              setShowViewRoleModal(true);
                            }}
                            className="flex-1 flex items-center justify-center gap-2 rounded px-3 py-2 text-[11px] font-medium text-slate-600 hover:bg-slate-100 transition-all"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            View
                          </button>
                          <button
                            onClick={() => {
                              setRoleToDelete(role);
                              setShowDeleteRoleModal(true);
                            }}
                            className="flex-1 flex items-center justify-center gap-2 rounded px-3 py-2 text-[11px] font-medium text-rose-600 hover:bg-rose-50 transition-all"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : !rolesLoading && (!roles || roles.length === 0) ? (
              <div className="col-span-full rounded-lg border border-line bg-slate-50 p-12 text-center animate-fade-up">
                <Shield className="mx-auto h-12 w-12 text-slate-300 mb-3" />
                <p className="text-sm font-medium text-slate-600 mb-2">No Roles Available</p>
                <p className="text-xs text-slate-500 mb-4">
                  Create your first role to get started with role-based access control.
                </p>
                <button
                  onClick={() => {
                    setRoleForm({ name: '', description: '', permissions: [] });
                    setShowAddRoleModal(true);
                  }}
                  className="inline-flex items-center gap-2 rounded-lg bg-gold-500 px-3 py-2 text-xs font-medium text-white hover:bg-gold-600 transition-all"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Create First Role
                </button>
              </div>
            ) : null}
          </div>
        )}

        {/* ROLE PERMISSIONS TAB */}
        {activeTab === 'permissions' && (
          <div className="space-y-8">
            {/* Page Description */}
            <div className="animate-fade-up">
              <h2 className="text-lg font-semibold text-navy-900 mb-2">Configure Role Permissions</h2>
              <p className="text-sm text-slate-500">Use the toggles below to grant or revoke permissions for each role. Changes are saved immediately and logged in the audit trail.</p>
            </div>

            {/* Status Message */}
            {saveStatus && (
              <div className={`p-3 rounded-lg text-sm font-medium animate-fade-up ${
                saveStatus.type === 'success'
                  ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                  : 'bg-rose-50 text-rose-700 border border-rose-200'
              }`}>
                {saveStatus.message}
              </div>
            )}

            {/* Loading State */}
            {rolesLoading && (
              <div className="flex items-center justify-center p-12 animate-fade-up">
                <Loader className="h-8 w-8 animate-spin text-blue-500 mr-3" />
                <p className="text-slate-600">Loading permissions...</p>
              </div>
            )}

            {/* Error State */}
            {rolesError && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 animate-fade-up">
                <div className="flex items-start gap-3">
                  <AlertCircle className="h-5 w-5 text-rose-600 mt-0.5" />
                  <div>
                    <p className="text-sm font-medium text-rose-900">Failed to load permissions</p>
                    <p className="text-xs text-rose-700 mt-1">{rolesError}</p>
                    <button
                      onClick={refreshRoles}
                      className="mt-2 text-sm text-rose-600 hover:text-rose-700 font-medium"
                    >
                      Try Again
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* Role Selector and Matrix */}
            {!rolesLoading && roles && roles.length > 0 && (
              <div className="space-y-6 animate-fade-up">
                {/* Role Selector Dropdown */}
                <div className="flex items-center gap-4">
                  <label htmlFor="role-select" className="text-sm font-medium text-slate-700">
                    Select Role to Manage Permissions:
                  </label>
                  <select
                    id="role-select"
                    value={selectedRoleForPermissions}
                    onChange={(e) => handleSelectRoleForPermissions(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-900 shadow-sm hover:border-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200 transition-all"
                  >
                    <option value="">-- Choose a Role --</option>
                    {roles.map(role => (
                      <option key={role.role} value={role.role}>
                        {role.role}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Module Tabs - Each Module as Separate Tab */}
                {selectedRoleForPermissions && (
                  <div className="space-y-4 animate-fade-up">
                    {/* Role Header */}
                    <div className="flex items-center justify-between rounded-lg border border-blue-200 bg-gradient-to-r from-blue-50 to-blue-100 p-4">
                      <h3 className="truncate text-base font-semibold text-navy-900 sm:text-lg">{selectedRoleForPermissions}</h3>
                    </div>

                    {/* Permission Matrix Table - All Modules and Permissions at Once */}
                    {selectedRoleForPermissions && (
                      <div className="space-y-4 animate-fade-up">
                        {/* Header with Grant/Revoke All buttons */}
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                          <h3 className="text-base font-semibold text-slate-900 sm:text-lg">View Only</h3>
                          <div className="flex flex-wrap gap-2 sm:gap-3">
                            <button
                              onClick={() => handleGrantAllPermissions(selectedRoleForPermissions)}
                              className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg border border-green-200 bg-green-50 px-3 py-2 text-sm font-medium text-green-700 transition-all hover:bg-green-100 sm:flex-none sm:px-4"
                            >
                              ✓ Grant All
                            </button>
                            <button
                              onClick={() => handleRevokeAllPermissions(selectedRoleForPermissions)}
                              className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-medium text-red-700 transition-all hover:bg-red-100 sm:flex-none sm:px-4"
                            >
                              ✕ Revoke All
                            </button>
                          </div>
                        </div>
                        <p className="text-sm text-slate-500">Configure module access for this role</p>

                        {/* Permission Matrix Table */}
                        <div className="table-scroll rounded-lg border border-slate-200 bg-white">
                          <table className="w-full min-w-[560px]">
                            {/* Table Header */}
                            <thead>
                              <tr className="border-b border-slate-200 bg-slate-50">
                                <th className="px-3 py-3 text-left text-xs font-semibold text-slate-900 sm:px-6 sm:py-4 sm:text-sm">Module</th>
                                <th className="px-3 py-3 text-center text-xs font-semibold text-slate-900 sm:px-6 sm:py-4 sm:text-sm">View</th>
                                <th className="px-3 py-3 text-center text-xs font-semibold text-slate-900 sm:px-6 sm:py-4 sm:text-sm">Create</th>
                                <th className="px-3 py-3 text-center text-xs font-semibold text-slate-900 sm:px-6 sm:py-4 sm:text-sm">Edit</th>
                                <th className="px-3 py-3 text-center text-xs font-semibold text-slate-900 sm:px-6 sm:py-4 sm:text-sm">Delete</th>
                              </tr>
                            </thead>

                            {/* Table Body */}
                            <tbody>
                              {MODULES.map((module, index) => {
                                const modulePerms = roles.find(r => r.role === selectedRoleForPermissions)?.permissions?.[module.key];
                                const allowedOps = module.ops || OPERATIONS;
                                const notApplicable = <span className="text-sm text-slate-300" title="Not applicable">—</span>;
                                return (
                                  <tr
                                    key={module.key}
                                    className={`border-b border-slate-200 transition-colors ${
                                      index % 2 === 0 ? 'bg-white' : 'bg-slate-50'
                                    } hover:bg-blue-50`}
                                  >
                                    {/* Module Name */}
                                    <td className="px-3 py-3 text-xs font-medium text-slate-900 sm:px-6 sm:py-4 sm:text-sm">
                                      {getModuleDisplayName(module.key)}
                                    </td>

                                    {/* View Permission */}
                                    <td className="px-3 py-3 text-center sm:px-6 sm:py-4">
                                      <label className="toggle-switch inline-block">
                                        <input
                                          type="checkbox"
                                          checked={modulePerms?.view ?? false}
                                          onChange={() => handlePermissionToggle(selectedRoleForPermissions, module.key, 'view')}
                                          disabled={savingCell === `${selectedRoleForPermissions}-${module.key}-view`}
                                        />
                                        <span className="toggle-slider"></span>
                                      </label>
                                    </td>

                                    {/* Create Permission */}
                                    <td className="px-3 py-3 text-center sm:px-6 sm:py-4">
                                      {allowedOps.includes('create') ? (
                                      <label className="toggle-switch inline-block">
                                        <input
                                          type="checkbox"
                                          checked={modulePerms?.create ?? false}
                                          onChange={() => handlePermissionToggle(selectedRoleForPermissions, module.key, 'create')}
                                          disabled={savingCell === `${selectedRoleForPermissions}-${module.key}-create`}
                                        />
                                        <span className="toggle-slider"></span>
                                      </label>
                                      ) : notApplicable}
                                    </td>

                                    {/* Edit Permission */}
                                    <td className="px-3 py-3 text-center sm:px-6 sm:py-4">
                                      {allowedOps.includes('edit') ? (
                                      <label className="toggle-switch inline-block">
                                        <input
                                          type="checkbox"
                                          checked={modulePerms?.edit ?? false}
                                          onChange={() => handlePermissionToggle(selectedRoleForPermissions, module.key, 'edit')}
                                          disabled={savingCell === `${selectedRoleForPermissions}-${module.key}-edit`}
                                        />
                                        <span className="toggle-slider"></span>
                                      </label>
                                      ) : notApplicable}
                                    </td>

                                    {/* Delete Permission */}
                                    <td className="px-3 py-3 text-center sm:px-6 sm:py-4">
                                      {allowedOps.includes('delete') ? (
                                      <label className="toggle-switch inline-block">
                                        <input
                                          type="checkbox"
                                          checked={modulePerms?.delete ?? false}
                                          onChange={() => handlePermissionToggle(selectedRoleForPermissions, module.key, 'delete')}
                                          disabled={savingCell === `${selectedRoleForPermissions}-${module.key}-delete`}
                                        />
                                        <span className="toggle-slider"></span>
                                      </label>
                                      ) : notApplicable}
                                    </td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>

                        {/* Special permissions (interview rounds, salary visibility, ...) */}
                        {Object.entries(SPECIAL_MODULES).map(([moduleKey, group]) => {
                          const groupPerms = roles.find(r => r.role === selectedRoleForPermissions)?.permissions?.[moduleKey];
                          return (
                            <div key={moduleKey} className="rounded-lg border border-slate-200 bg-white">
                              <div className="border-b border-slate-200 bg-slate-50 px-3 py-3 sm:px-6 sm:py-4">
                                <h4 className="text-sm font-semibold text-slate-900 sm:text-base">{group.title}</h4>
                                <p className="mt-0.5 text-xs text-slate-500 sm:text-sm">{group.description}</p>
                              </div>
                              <ul className="divide-y divide-slate-200">
                                {group.permissions.map(({ key, step, title, description }) => (
                                  <li key={key} className="flex items-center justify-between gap-4 px-3 py-3 sm:px-6 sm:py-4">
                                    <div className="min-w-0">
                                      <p className="text-sm font-medium text-slate-900">
                                        <span className="mr-2 inline-block rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-slate-600">
                                          {step}
                                        </span>
                                        {title}
                                      </p>
                                      <p className="mt-0.5 text-xs text-slate-500">{description}</p>
                                    </div>
                                    <label className="toggle-switch inline-block shrink-0">
                                      <input
                                        type="checkbox"
                                        checked={groupPerms?.[key] ?? false}
                                        onChange={() => handlePermissionToggle(selectedRoleForPermissions, moduleKey, key)}
                                        disabled={savingCell === `${selectedRoleForPermissions}-${moduleKey}-${key}`}
                                        aria-label={`${title} for ${selectedRoleForPermissions}`}
                                      />
                                      <span className="toggle-slider"></span>
                                    </label>
                                  </li>
                                ))}
                              </ul>
                            </div>
                          );
                        })}

                        {/* Success/Error Messages */}
                        {saveStatus && (
                          <div
                            className={`p-4 rounded-lg text-sm font-medium ${
                              saveStatus.type === 'success'
                                ? 'bg-green-50 text-green-800 border border-green-200'
                                : 'bg-red-50 text-red-800 border border-red-200'
                            }`}
                          >
                            {saveStatus.message}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Bulk Actions at Bottom */}
                    <div className="flex gap-2 flex-wrap pt-4 border-t border-slate-200">
                      <button
                        onClick={() => handleGrantAllPermissions(selectedRoleForPermissions)}
                        className="flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-600 transition-all disabled:opacity-50"
                        disabled={savingCell !== null}
                      >
                        <Check className="h-4 w-4" />
                        Grant All Permissions
                      </button>
                      <button
                        onClick={() => handleRevokeAllPermissions(selectedRoleForPermissions)}
                        className="flex items-center gap-2 rounded-lg bg-rose-500 px-4 py-2 text-sm font-medium text-white hover:bg-rose-600 transition-all disabled:opacity-50"
                        disabled={savingCell !== null}
                      >
                        <X className="h-4 w-4" />
                        Revoke All Permissions
                      </button>
                    </div>
                  </div>
                )}

                {/* No Role Selected */}
                {!selectedRoleForPermissions && (
                  <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-12 text-center animate-fade-up">
                    <Shield className="mx-auto h-12 w-12 text-slate-300 mb-3" />
                    <p className="text-sm font-medium text-slate-600">Select a role to view and manage its permissions</p>
                  </div>
                )}
              </div>
            )}

            {/* Empty State */}
            {!rolesLoading && (!roles || roles.length === 0) && (
              <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-12 text-center animate-fade-up">
                <Shield className="mx-auto h-12 w-12 text-slate-300 mb-3" />
                <p className="text-sm font-medium text-slate-600">No roles available</p>
                <p className="text-xs text-slate-500 mt-1">Create roles in the Role Management tab first</p>
              </div>
            )}
          </div>
        )}

        {/* TEAM MANAGEMENT TAB */}
        {activeTab === 'teams' && (
          <TeamManagement />
        )}

        {/* AUDIT LOGS TAB */}
        {activeTab === 'audit' && canViewAudit && <AuditLogsPanel />}

      </div>

      {/* Add Staff Modal */}
      {showAddStaffModal && (
        <div className="modal-scrim">
          <div className="modal-panel animate-scale-in sm:max-w-md">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-[16px] font-semibold text-navy-900">Add Staff Member</h3>
              <button
                onClick={() => setShowAddStaffModal(false)}
                className="text-slate-400 hover:text-navy-900 transition-all"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleAddStaff} className="space-y-4" autoComplete="off">
              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Name*</label>
                <input
                  type="text"
                  required
                  placeholder="Full name"
                  value={staffForm.name}
                  onChange={(e) => setStaffForm({ ...staffForm, name: e.target.value })}
                  autoComplete="off"
                  name="staff-name"
                  className="input-base w-full"
                />
              </div>

              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Employee ID*</label>
                <input
                  type="text"
                  required
                  placeholder="Employee ID from the directory"
                  value={staffForm.employee_id}
                  onChange={(e) => setStaffForm({ ...staffForm, employee_id: e.target.value })}
                  autoComplete="off"
                  name="staff-employee-id"
                  className="input-base w-full"
                />
                <p className="mt-1 text-[11px] text-slate-500">Must match a working person in the Employee Directory.</p>
              </div>

              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Email*</label>
                <input
                  type="email"
                  required
                  placeholder="email@company.com"
                  value={staffForm.email}
                  onChange={(e) => setStaffForm({ ...staffForm, email: e.target.value })}
                  autoComplete="off"
                  name="staff-email"
                  className="input-base w-full"
                />
              </div>

              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Password*</label>
                <input
                  type="password"
                  required
                  placeholder="Enter password"
                  value={staffForm.password}
                  onChange={(e) => setStaffForm({ ...staffForm, password: e.target.value })}
                  autoComplete="new-password"
                  name="staff-password"
                  className="input-base w-full"
                />
              </div>

              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Role*</label>
                <select
                  required
                  value={staffForm.role}
                  onChange={(e) => setStaffForm({ ...staffForm, role: e.target.value })}
                  className="input-base w-full"
                >
                  <option value="">Select Role</option>
                  {roles && roles.length > 0 ? (
                    roles.map((role) => (
                      <option key={role.role} value={role.role}>
                        {role.role}
                      </option>
                    ))
                  ) : (
                    <option disabled>Loading roles...</option>
                  )}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Department</label>
                <select
                  value={staffForm.department}
                  onChange={(e) => setStaffForm({ ...staffForm, department: e.target.value })}
                  className="input-base w-full"
                >
                  <option value="">Select department (optional)</option>
                  {departmentOptions.names.map((name) => (
                    <option key={name} value={name}>{name}</option>
                  ))}
                </select>
                {departmentOptions.names.length === 0 && (
                  <p className="mt-1 text-[11px] text-slate-500">
                    No departments yet. Add them from Team Management → Manage Departments.
                  </p>
                )}
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddStaffModal(false)}
                  className="flex-1 rounded-lg border border-line px-4 py-2 text-[12.5px] font-medium text-slate-600 hover:bg-slate-50 transition-all"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="flex-1 rounded-lg bg-gold-500 px-4 py-2 text-[12.5px] font-semibold text-white hover:bg-gold-600 transition-all disabled:opacity-50"
                >
                  {loading ? 'Adding...' : 'Add Staff'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit Staff Modal */}
      {showEditStaffModal && editingStaff && (
        <div className="modal-scrim">
          <div className="modal-panel animate-scale-in sm:max-w-md">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h3 className="text-[16px] font-semibold text-navy-900">Edit Staff Member</h3>
                <p className="text-[12px] text-slate-500 mt-1">{editingStaff.name}</p>
              </div>
              <button
                onClick={() => {
                  setShowEditStaffModal(false);
                  setEditingStaff(null);
                }}
                className="text-slate-400 hover:text-navy-900 transition-all"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleUpdateStaff} className="space-y-4">
              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Employee ID*</label>
                <input
                  type="text"
                  required
                  placeholder="Employee ID from the directory"
                  value={staffForm.employee_id}
                  onChange={(e) => setStaffForm({ ...staffForm, employee_id: e.target.value })}
                  className="input-base w-full"
                />
                <p className="mt-1 text-[11px] text-slate-500">A new ID must match a working person in the Employee Directory. The current ID can stay until it is changed.</p>
              </div>

              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Email</label>
                <input
                  type="email"
                  value={staffForm.email}
                  onChange={(e) => setStaffForm({ ...staffForm, email: e.target.value })}
                  className="input-base w-full"
                />
              </div>

              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Role</label>
                <select
                  value={staffForm.role}
                  onChange={(e) => setStaffForm({ ...staffForm, role: e.target.value })}
                  className="input-base w-full"
                >
                  <option value="">Select Role</option>
                  {roles && roles.length > 0 ? (
                    roles.map((role) => (
                      <option key={role.role} value={role.role}>
                        {role.role}
                      </option>
                    ))
                  ) : (
                    <option disabled>Loading roles...</option>
                  )}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Department</label>
                <select
                  value={staffForm.department}
                  onChange={(e) => setStaffForm({ ...staffForm, department: e.target.value })}
                  className="input-base w-full"
                >
                  {!staffForm.department && <option value="">Select department</option>}
                  {departmentOptions.legacy && (
                    <option value={departmentOptions.legacy}>{departmentOptions.legacy} (current, not in list)</option>
                  )}
                  {departmentOptions.names.map((name) => (
                    <option key={name} value={name}>{name}</option>
                  ))}
                </select>
                {departmentOptions.legacy && staffForm.department === departmentOptions.legacy && (
                  <p className="mt-1 text-[11px] text-amber-600">
                    "{departmentOptions.legacy}" is not a managed department. Pick one from the list to update it.
                  </p>
                )}
              </div>

              {/* Password Reset Section */}
              <div className="pt-3 border-t border-line">
                <button
                  type="button"
                  onClick={() => setShowPasswordReset(!showPasswordReset)}
                  className="flex items-center gap-2 text-[11.5px] font-semibold text-gold-600 hover:text-gold-700 transition-all"
                >
                  <Lock className="h-3.5 w-3.5" />
                  {showPasswordReset ? 'Hide' : 'Reset Password'}
                </button>

                {showPasswordReset && (
                  <div className="mt-3 space-y-3 p-3 rounded-lg bg-gold-50 border border-gold-200">
                    <p className="text-[10.5px] text-slate-600">
                      Set a new password for this user. The user will be able to login with the new password.
                    </p>

                    <div>
                      <label className="mb-1 block text-[11.5px] font-medium text-slate-600">New Password*</label>
                      <input
                        type={showResetPasswordField ? 'text' : 'password'}
                        placeholder="Enter new password (min. 6 characters)"
                        value={resetPasswordForm.newPassword}
                        onChange={(e) => setResetPasswordForm({ ...resetPasswordForm, newPassword: e.target.value })}
                        className="input-base w-full"
                      />
                      <button
                        type="button"
                        onClick={() => setShowResetPasswordField(!showResetPasswordField)}
                        className="mt-1 text-[10px] text-slate-500 hover:text-slate-700"
                      >
                        {showResetPasswordField ? '◉ Show' : '○ Hide'}
                      </button>
                    </div>

                    <div>
                      <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Confirm Password*</label>
                      <input
                        type={showConfirmPasswordField ? 'text' : 'password'}
                        placeholder="Confirm new password"
                        value={resetPasswordForm.confirmPassword}
                        onChange={(e) => setResetPasswordForm({ ...resetPasswordForm, confirmPassword: e.target.value })}
                        className="input-base w-full"
                      />
                      <button
                        type="button"
                        onClick={() => setShowConfirmPasswordField(!showConfirmPasswordField)}
                        className="mt-1 text-[10px] text-slate-500 hover:text-slate-700"
                      >
                        {showConfirmPasswordField ? '◉ Show' : '○ Hide'}
                      </button>
                    </div>

                    <button
                      type="button"
                      onClick={handleResetPassword}
                      disabled={resetPasswordLoading || !resetPasswordForm.newPassword.trim() || !resetPasswordForm.confirmPassword.trim()}
                      className="w-full flex items-center justify-center gap-2 rounded-lg bg-gold-500 px-3 py-2 text-[11.5px] font-semibold text-white hover:bg-gold-600 transition-all disabled:opacity-50"
                    >
                      {resetPasswordLoading ? (
                        <>
                          <Loader className="h-3.5 w-3.5 animate-spin" />
                          Resetting...
                        </>
                      ) : (
                        <>
                          <Lock className="h-3.5 w-3.5" />
                          Reset Password
                        </>
                      )}
                    </button>
                  </div>
                )}
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setShowEditStaffModal(false);
                    setEditingStaff(null);
                    setShowPasswordReset(false);
                    setResetPasswordForm({ newPassword: '', confirmPassword: '' });
                  }}
                  className="flex-1 rounded-lg border border-line px-4 py-2 text-[12.5px] font-medium text-slate-600 hover:bg-slate-50 transition-all"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="flex-1 rounded-lg bg-gold-500 px-4 py-2 text-[12.5px] font-semibold text-white hover:bg-gold-600 transition-all disabled:opacity-50"
                >
                  {loading ? 'Updating...' : 'Update Staff'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Add Role Modal */}
      {showAddRoleModal && (
        <div className="modal-scrim">
          <div className="modal-panel animate-scale-in sm:max-w-md">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-[16px] font-semibold text-navy-900">Create New Role</h3>
              <button
                onClick={() => setShowAddRoleModal(false)}
                className="text-slate-400 hover:text-navy-900 transition-all"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleAddRole} className="space-y-4">
              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Role Name*</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Senior HR Manager"
                  value={roleForm.name}
                  onChange={(e) => setRoleForm({ ...roleForm, name: e.target.value })}
                  className="input-base w-full"
                />
              </div>

              <div>
                <label className="mb-1 block text-[11.5px] font-medium text-slate-600">Description</label>
                <textarea
                  placeholder="Describe the role and its responsibilities (optional)"
                  value={roleForm.description}
                  onChange={(e) => setRoleForm({ ...roleForm, description: e.target.value })}
                  className="input-base w-full resize-none"
                  rows={3}
                />
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddRoleModal(false)}
                  className="flex-1 rounded-lg border border-line px-4 py-2 text-[12.5px] font-medium text-slate-600 hover:bg-slate-50 transition-all"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading || !roleForm.name.trim()}
                  className="flex-1 rounded-lg bg-gold-500 px-4 py-2 text-[12.5px] font-semibold text-white hover:bg-gold-600 transition-all disabled:opacity-50"
                >
                  {loading ? 'Creating...' : 'Create Role'}
                </button>
              </div>

              <div className="mt-4 p-3 bg-blue-50 border border-blue-200 rounded-lg text-[11px] text-blue-800">
                <p><strong>Note:</strong> If the role name contains "admin" or "super", all system permissions will be automatically granted. Configure permissions for other roles in the "Role Permissions" tab.</p>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* View Role Modal */}
      {showViewRoleModal && selectedRole && (
        <div className="modal-scrim">
          <div className="modal-panel animate-scale-in sm:max-w-2xl">
            <div className="mb-6 flex items-center justify-between">
              <div>
                <h3 className="text-[18px] font-semibold text-navy-900">{selectedRole.role}</h3>
                {selectedRole.description && (
                  <p className="text-[12px] text-slate-500 mt-1">{selectedRole.description}</p>
                )}
              </div>
              <button
                onClick={() => {
                  setShowViewRoleModal(false);
                  setSelectedRole(null);
                }}
                className="text-slate-400 hover:text-navy-900 transition-all"
              >
                ✕
              </button>
            </div>

            <div className="grid grid-cols-2 gap-4 mb-6 pb-6 border-b border-line">
              <div className="card p-4 bg-gradient-to-br from-gold-50 to-gold-100/50">
                <p className="text-xs text-slate-600 mb-1">Total Users</p>
                <p className="text-2xl font-bold text-navy-900">
                  {users ? users.filter(u => u.role === selectedRole.role).length : 0}
                </p>
              </div>
              <div className="card p-4 bg-gradient-to-br from-purple-50 to-purple-100/50">
                <p className="text-xs text-slate-600 mb-1">Permissions Assigned</p>
                <p className="text-2xl font-bold text-navy-900">
                  {selectedRole.permissions ? Object.values(selectedRole.permissions).flat().filter(p => p).length : 0}
                </p>
              </div>
            </div>

            <div className="mt-6 flex gap-2 pt-6 border-t border-line">
              <button
                onClick={() => {
                  setShowViewRoleModal(false);
                  setSelectedRole(null);
                }}
                className="flex-1 rounded-lg bg-slate-100 px-4 py-2 text-[12.5px] font-medium text-slate-700 hover:bg-slate-200 transition-all"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Delete Role Modal */}
      {showDeleteRoleModal && roleToDelete && (
        <div className="modal-scrim">
          <div className="modal-panel animate-scale-in sm:max-w-md">
            <div className="mb-4 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-rose-100 text-rose-600">
                  <Trash2 className="h-5 w-5" />
                </div>
                <h3 className="text-[16px] font-semibold text-navy-900">Delete Role</h3>
              </div>
              <button
                onClick={() => {
                  setShowDeleteRoleModal(false);
                  setRoleToDelete(null);
                  setDeletionReason('');
                }}
                className="text-slate-400 hover:text-navy-900 transition-all"
              >
                ✕
              </button>
            </div>

            <div className="mb-4 p-4 bg-rose-50 border border-rose-200 rounded-lg">
              <p className="text-sm text-rose-800">
                <strong>Warning:</strong> You are about to delete the role "<strong>{roleToDelete.name}</strong>". This action cannot be undone. All users assigned to this role will need to be reassigned.
              </p>
            </div>

            <form onSubmit={(e) => { e.preventDefault(); confirmDeleteRole(); }} className="space-y-4">
              <div>
                <label className="mb-2 block text-[11.5px] font-medium text-slate-600">
                  Reason for Deletion* <span className="text-rose-600">(required)</span>
                </label>
                <textarea
                  required
                  placeholder="Enter reason for deleting this role..."
                  value={deletionReason}
                  onChange={(e) => setDeletionReason(e.target.value)}
                  className="input-base w-full h-24 resize-none"
                />
              </div>

              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => {
                    setShowDeleteRoleModal(false);
                    setRoleToDelete(null);
                    setDeletionReason('');
                  }}
                  className="flex-1 rounded-lg border border-line px-4 py-2 text-[12.5px] font-medium text-slate-600 hover:bg-slate-50 transition-all"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading || !deletionReason.trim()}
                  className="flex-1 flex items-center justify-center gap-2 rounded-lg bg-rose-500 px-4 py-2 text-[12.5px] font-semibold text-white hover:bg-rose-600 transition-all disabled:opacity-50"
                >
                  <Trash2 className="h-4 w-4" />
                  {loading ? 'Deleting...' : 'Delete Role'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      <Footer />
    </Fragment>
  );
}

export default Administration;
