/**
 * API Service - Centralized API calls with authentication
 * Handles token injection, error handling, and request/response formatting
 */

import { API_BASE_URL } from './config';
import { BUSINESS_UNIT_HEADER, BUSINESS_UNIT_STORAGE_KEY, normalizeBusinessUnit } from '../data/businessUnit';

/**
 * Get authorization token from localStorage
 */
function getAuthToken() {
  return localStorage.getItem('authToken');
}

function getActiveBusinessUnit() {
  try {
    return normalizeBusinessUnit(localStorage.getItem(BUSINESS_UNIT_STORAGE_KEY));
  } catch {
    return null;
  }
}

/**
 * Build request headers with optional authentication
 */
function buildHeaders(includeAuth = true) {
  const headers = {
    'Content-Type': 'application/json',
  };

  if (includeAuth) {
    const token = getAuthToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
  }

  const unit = getActiveBusinessUnit();
  if (unit) {
    headers[BUSINESS_UNIT_HEADER] = unit;
  }

  return headers;
}

/**
 * Handle API response errors
 */
async function handleResponse(response) {
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    let detail = data.detail || `API Error: ${response.status}`;
    if (typeof detail !== 'string') {
      detail = Array.isArray(detail)
        ? detail.map((d) => d.msg || JSON.stringify(d)).join(', ')
        : JSON.stringify(detail);
    }
    if (response.status === 401) {
      detail =
        detail === 'Invalid token' || detail.toLowerCase().includes('token')
          ? 'Session expired or invalid. Please log in again.'
          : detail;
    }
    const error = new Error(detail);
    error.status = response.status;
    error.data = data;
    throw error;
  }

  return response.json().catch(() => ({}));
}

const GET_CACHE_MS = 30 * 1000;
const REQUEST_TIMEOUT_MS = 20 * 1000;
const getCache = new Map();
const inflightGets = new Map();

export function clearApiCache() {
  getCache.clear();
  inflightGets.clear();
}

function cacheKey(url) {
  return `${getActiveBusinessUnit() || ''}|${getAuthToken() || ''}|${url}`;
}

/**
 * Generic fetch wrapper.
 * Identical GETs share one in-flight request and a short cache, so returning to a
 * screen does not wait on the network again. Any write clears that cache.
 */
async function request(endpoint, options = {}) {
  const url = `${API_BASE_URL}${endpoint}`;
  const { includeAuth = true, headers: customHeaders, cache = true, ...rest } = options;
  const method = String(rest.method || 'GET').toUpperCase();

  if (includeAuth && !getAuthToken()) {
    const error = new Error('Session expired or invalid. Please log in again.');
    error.status = 401;
    throw error;
  }

  const config = {
    ...rest,
    method,
    headers: {
      ...buildHeaders(includeAuth),
      ...(customHeaders || {}),
    },
  };

  const key = cacheKey(url);
  if (method === 'GET' && cache) {
    const hit = getCache.get(key);
    if (hit && Date.now() - hit.at < GET_CACHE_MS) return hit.data;
    const pending = inflightGets.get(key);
    if (pending) return pending;
  } else if (method !== 'GET') {
    clearApiCache();
  }

  const run = (async () => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
    try {
      const response = await fetch(url, { ...config, signal: controller.signal });
      const data = await handleResponse(response);
      if (method === 'GET' && cache) getCache.set(key, { at: Date.now(), data });
      return data;
    } catch (error) {
      if (error?.name === 'AbortError') {
        const timeout = new Error('The server took too long to respond. Try again.');
        timeout.status = 408;
        throw timeout;
      }
      console.error(`[API] Error on ${endpoint}:`, error);
      throw error;
    } finally {
      clearTimeout(timer);
      inflightGets.delete(key);
    }
  })();

  if (method === 'GET' && cache) inflightGets.set(key, run);
  return run;
}

/**
 * API Client Methods
 */

// ==================== Authentication ====================

export const authAPI = {
  /**
   * Register new user (Admin only)
   */
  register: (data) =>
    request('/auth/register', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /**
   * Tell the backend the session is ending (recorded in the audit trail).
   * The token is read synchronously, before the caller clears localStorage.
   */
  logout: () => {
    const token = getAuthToken();
    return request('/auth/logout', {
      method: 'POST',
      includeAuth: false,
      keepalive: true,
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
    });
  },

  /**
   * Login user
   */
  login: (username, password) =>
    request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
      includeAuth: false,
    }),

  /**
   * Get current user info
   */
  getMe: () => request('/auth/me', { method: 'GET' }),

  /**
   * Change password
   */
  changePassword: (oldPassword, newPassword) =>
    request('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({
        old_password: oldPassword,
        new_password: newPassword,
      }),
    }),

  /**
   * List all users (admin only)
   */
  listUsers: (activeOnly = true) =>
    request(`/auth/users?active_only=${activeOnly}`, { method: 'GET' }),

  /**
   * Get specific user
   */
  getUser: (userId) => request(`/auth/users/${userId}`, { method: 'GET' }),

  /**
   * Assign role to user
   */
  assignRole: (userId, role) =>
    request(`/auth/users/${userId}/role`, {
      method: 'POST',
      body: JSON.stringify({ role }),
    }),

  /**
   * Deactivate user
   */
  deactivateUser: (userId) =>
    request(`/auth/users/${userId}/deactivate`, { method: 'POST' }),

  /**
   * Activate user
   */
  activateUser: (userId) =>
    request(`/auth/users/${userId}/activate`, { method: 'POST' }),

  /**
   * Update user information (admin only)
   */
  updateUser: (userId, data) =>
    request(`/auth/users/${userId}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  /**
   * Delete user (admin only)
   */
  deleteUser: (userId) =>
    request(`/auth/users/${userId}`, { method: 'DELETE' }),

  /**
   * Permanently delete user (admin only)
   */
  hardDeleteUser: (userId) =>
    request(`/auth/users/${userId}/hard-delete`, { method: 'DELETE' }),

  /**
   * Reset another user's password (admin only)
   */
  resetPassword: (userId, newPassword) =>
    request(`/auth/users/${userId}/reset-password`, {
      method: 'POST',
      body: JSON.stringify({ new_password: newPassword }),
    }),
};

// ==================== Permissions ====================

export const permissionAPI = {
  /**
   * Get current user's permissions (V2 - Cached)
   */
  getMyPermissions: () =>
    request('/v2/permissions/my-permissions', { method: 'GET' }),

  /**
   * Check if user has specific permission
   */
  checkPermission: (module, action) =>
    request(`/permissions/check?module=${module}&action=${action}`, {
      method: 'GET',
    }),

  /**
   * Get accessible modules for user
   */
  getAccessibleModules: () =>
    request('/permissions/modules', { method: 'GET' }),

  /**
   * List all roles with permissions (V2 - Cached)
   */
  listRoles: () => request('/v2/permissions/all-roles', { method: 'GET' }),

  /**
   * Get specific role permissions
   */
  getRolePermissions: (role) =>
    request(`/permissions/roles/${encodeURIComponent(role)}/permissions`, {
      method: 'GET',
    }),

  /**
   * Toggle permission for role (using optimized bulk endpoint)
   */
  togglePermission: (role, module, action, value = true) =>
    request(`/v2/permissions/roles/${encodeURIComponent(role)}/bulk-toggle`, {
      method: 'POST',
      body: JSON.stringify({
        role,
        updates: [{ module, action, value }]
      }),
    }),

  /**
   * Update all permissions for role (uses V2 optimized batch endpoint)
   */
  updateRolePermissions: (role, permissions) => {
    // Check size to decide between sync and async
    const totalPerms = Object.values(permissions).reduce((sum, module) => {
      return sum + Object.keys(module).length;
    }, 0);
    
    // Use batch-update for optimal performance
    return request(`/v2/permissions/roles/${encodeURIComponent(role)}/batch-update`, {
      method: 'POST',
      body: JSON.stringify({
        role,
        permissions
      }),
    });
  },

  /**
   * Bulk toggle multiple permissions (V2 optimized)
   */
  bulkTogglePermissions: (role, updates) =>
    request(`/v2/permissions/roles/${encodeURIComponent(role)}/bulk-toggle`, {
      method: 'POST',
      body: JSON.stringify({ role, updates }),
    }),

  /**
   * Create a new role (admin only)
   */
  createRole: (roleName, description = '', permissions = null) =>
    request('/permissions/roles/create', {
      method: 'POST',
      body: JSON.stringify({
        role: roleName,
        description: description,
        permissions: permissions
      }),
    }),

  /**
   * Delete a role (admin only)
   */
  deleteRole: (role, reason = '') =>
    request(`/permissions/roles/${encodeURIComponent(role)}`, {
      method: 'DELETE',
      body: JSON.stringify({ reason: reason }),
    }),

  /**
   * Get cache stats (V2 performance monitoring)
   */
  getCacheStats: () =>
    request('/v2/permissions/cache/stats', { method: 'GET' }),

  /**
   * Clear permission caches (V2)
   */
  clearCaches: (pattern = null) =>
    request(`/v2/permissions/cache/clear${pattern ? `?pattern=${pattern}` : ''}`, {
      method: 'POST',
    }),
};

// ==================== Team Management ====================

export const teamAPI = {
  /**
   * Get all teams
   */
  getAll: () => request('/admin/teams', { method: 'GET' }),

  /**
   * Search teams
   */
  search: (query) =>
    request(`/admin/teams/search?query=${encodeURIComponent(query)}`, {
      method: 'GET',
    }),

  /**
   * Get specific team
   */
  getById: (teamId) =>
    request(`/admin/teams/${teamId}`, { method: 'GET' }),

  /**
   * Create team
   */
  create: (data) =>
    request('/admin/teams', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /**
   * Update team
   */
  update: (teamId, data) =>
    request(`/admin/teams/${teamId}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  /**
   * Deactivate team
   */
  deactivate: (teamId) =>
    request(`/admin/teams/${teamId}/deactivate`, { method: 'POST' }),

  /**
   * Delete team permanently
   */
  delete: (teamId) =>
    request(`/admin/teams/${teamId}`, { method: 'DELETE' }),

  /**
   * Get team members
   */
  getMembers: (teamId) =>
    request(`/admin/teams/${teamId}/members`, { method: 'GET' }),

  /**
   * Add member to team
   */
  addMember: (teamId, data) =>
    request(`/admin/teams/${teamId}/members`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /**
   * Update member role
   */
  updateMemberRole: (teamId, userId, data) =>
    request(`/admin/teams/${teamId}/members/${userId}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  /**
   * Remove member from team
   */
  removeMember: (teamId, userId) =>
    request(`/admin/teams/${teamId}/members/${userId}`, { method: 'DELETE' }),
};

// ==================== Organization Hierarchy ====================

export const orgAPI = {
  /** Full organization tree from the CEO down (includes access flags for this role). */
  getTree: () => request('/org-hierarchy/tree', { method: 'GET' }),

  getEmployee: (employeeId) =>
    request(`/org-hierarchy/employees/${employeeId}`, { method: 'GET' }),

  /** Team Management teams that still need a team lead on the tree. */
  getTeams: () => request('/org-hierarchy/teams', { method: 'GET' }),

  /** Employee Directory people who can still be added to the tree. */
  getCandidates: (search = '', { forLead = false } = {}) => {
    const params = new URLSearchParams();
    if (search) params.set('search', search);
    if (forLead) params.set('for_lead', 'true');
    const query = params.toString();
    return request(`/org-hierarchy/candidates${query ? `?${query}` : ''}`, { method: 'GET' });
  },

  listEmployees: (params = {}) => {
    const queryString = new URLSearchParams(params).toString();
    return request(`/org-hierarchy/employees${queryString ? `?${queryString}` : ''}`, {
      method: 'GET',
    });
  },

  createEmployee: (data) =>
    request('/org-hierarchy/employees', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  updateEmployee: (employeeId, data) =>
    request(`/org-hierarchy/employees/${employeeId}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  deleteEmployee: (employeeId) =>
    request(`/org-hierarchy/employees/${employeeId}`, { method: 'DELETE' }),

  /** JPEG / PNG / WebP, at most 2 MB. Needs organizationTree.edit. */
  uploadPhoto: async (employeeId, file) => {
    const token = getAuthToken();
    const body = new FormData();
    body.append('file', file);
    const response = await fetch(`${API_BASE_URL}/org-hierarchy/employees/${employeeId}/photo`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      body,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || data.message || 'Could not upload the photo');
    }
    return data;
  },

  removePhoto: (employeeId) =>
    request(`/org-hierarchy/employees/${employeeId}/photo`, { method: 'DELETE' }),
};

// ==================== Department Management ====================

export const departmentAPI = {
  /** Who can lead a department (Employee Directory) and who they can report to (CEO / executives). */
  getOrgOptions: () => request('/admin/departments/org-options', { method: 'GET' }),

  /** Who works in a department: Employee Directory people and organization-tree people. */
  getPeople: (departmentId) =>
    request(`/admin/departments/${departmentId}/people`, { method: 'GET' }),

  /**
   * Get all departments
   */
  getAll: (includeInactive = false) =>
    request(`/admin/departments?include_inactive=${includeInactive}`, { method: 'GET' }),

  /**
   * Search departments
   */
  search: (query) =>
    request(`/admin/departments/search?query=${encodeURIComponent(query)}`, {
      method: 'GET',
    }),

  /**
   * Get specific department
   */
  getById: (departmentId) =>
    request(`/admin/departments/${departmentId}`, { method: 'GET' }),

  /**
   * Create department
   */
  create: (data) =>
    request('/admin/departments', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  /**
   * Update department
   */
  update: (departmentId, data) =>
    request(`/admin/departments/${departmentId}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  /**
   * Deactivate department
   */
  deactivate: (departmentId) =>
    request(`/admin/departments/${departmentId}/deactivate`, { method: 'POST' }),

  /**
   * Reactivate department
   */
  reactivate: (departmentId) =>
    request(`/admin/departments/${departmentId}/reactivate`, { method: 'POST' }),

  /**
   * Delete department permanently
   */
  delete: (departmentId) =>
    request(`/admin/departments/${departmentId}`, { method: 'DELETE' }),
};

// ==================== Audit Logs ====================

export const auditAPI = {
  /**
   * List audit entries (newest first)
   * @param {{search?, action?, module?, status?, date_from?, date_to?, limit?, offset?}} params
   */
  list: (params = {}) => {
    const query = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')
    ).toString();
    return request(`/admin/audit-logs${query ? `?${query}` : ''}`, { method: 'GET' });
  },

  /**
   * Distinct actions and modules for filter dropdowns
   */
  filters: () => request('/admin/audit-logs/filters', { method: 'GET' }),
};

/**
 * Recruitment & Walk-Ins API
 */
export const recruitmentAPI = {
  /** Log a new walk-in (round 1). `assign_to` optionally allocates the next round. */
  createCandidate: (data) =>
    request('/recruitment/candidates', { method: 'POST', body: JSON.stringify(data) }),

  /** Update the walk-in details (HR) */
  updateCandidate: (candidateId, data) =>
    request(`/recruitment/candidates/${candidateId}`, { method: 'PUT', body: JSON.stringify(data) }),

  /** @param {{search?, stage?, department?, limit?, offset?}} params */
  listCandidates: (params = {}) => {
    const query = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')
    ).toString();
    return request(`/recruitment/candidates${query ? `?${query}` : ''}`, { method: 'GET' });
  },

  getCandidate: (candidateId) => request(`/recruitment/candidates/${candidateId}`, { method: 'GET' }),

  /** Staff who can be allocated an interview round */
  getInterviewers: () => request('/recruitment/interviewers', { method: 'GET' }),

  /** HR: allocate (or re-allocate) the pending round to a person */
  allocate: (candidateId, assignTo) =>
    request(`/recruitment/candidates/${candidateId}/allocate`, {
      method: 'POST',
      body: JSON.stringify({ assign_to: assignTo }),
    }),

  /** Allocated interviewer: save the current round's notes */
  saveRound: (candidateId, data) =>
    request(`/recruitment/candidates/${candidateId}/round`, { method: 'PUT', body: JSON.stringify(data) }),

  /** Allocated interviewer: finish the round. decision = 'final' | 'next' | 'reject' */
  decideRound: (candidateId, data) =>
    request(`/recruitment/candidates/${candidateId}/round/decision`, { method: 'POST', body: JSON.stringify(data) }),

  /** Final HR discussion. decision = undefined (save only) | 'select' | 'reject' */
  finalDiscussion: (candidateId, data) =>
    request(`/recruitment/candidates/${candidateId}/final`, { method: 'POST', body: JSON.stringify(data) }),

  /** HR: close a candidate early with a reason */
  reject: (candidateId, reason) =>
    request(`/recruitment/candidates/${candidateId}/reject`, { method: 'POST', body: JSON.stringify({ reason }) }),

  /** Active staff who can be named as salary approver in the final HR discussion */
  getApprovers: () => request('/recruitment/approvers', { method: 'GET' }),

  /** PDF, or a photo of the resume (JPEG / PNG / WebP), at most 5 MB. Returns the updated candidate. */
  uploadResume: async (candidateId, file) => {
    if (!getAuthToken()) {
      const error = new Error('Session expired or invalid. Please log in again.');
      error.status = 401;
      throw error;
    }
    const headers = buildHeaders(true);
    delete headers['Content-Type']; // the browser sets the multipart boundary itself
    const body = new FormData();
    body.append('file', file);
    const response = await fetch(`${API_BASE_URL}/recruitment/candidates/${candidateId}/resume`, {
      method: 'POST',
      headers,
      body,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || data.message || 'Could not upload the resume');
    clearApiCache();
    return data;
  },

  removeResume: (candidateId) =>
    request(`/recruitment/candidates/${candidateId}/resume`, { method: 'DELETE' }),

  /** The resume file as a Blob (PDF or image). Same access as opening the candidate. */
  getResume: async (candidateId) => {
    const { blob } = await requestFile(`/recruitment/candidates/${candidateId}/resume`, { method: 'GET' });
    return blob;
  },
};

/**
 * Like request(), but for file downloads: returns { blob, filename } instead of parsed JSON.
 * Errors are reported exactly like request() (JSON `detail` from the server).
 */
async function requestFile(endpoint, options = {}) {
  if (!getAuthToken()) {
    const error = new Error('Session expired or invalid. Please log in again.');
    error.status = 401;
    throw error;
  }
  const response = await fetch(`${API_BASE_URL}${endpoint}`, { ...options, headers: buildHeaders(true) });
  if (!response.ok) await handleResponse(response);
  const disposition = response.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="?([^";]+)"?/i);
  return { blob: await response.blob(), filename: match ? match[1] : null };
}

// ==================== Daily HR Reports ====================

export const reportsAPI = {
  /** Months that have report data, newest first: { months: [{ value: 'YYYY-MM', label }], current } */
  getMonths: () => request('/reports/months', { method: 'GET' }),

  /** Daily recruitment summary (walk-ins, interviews, selected, rejected, joined) */
  getRecruitment: (month) => request(`/reports/recruitment?month=${encodeURIComponent(month)}`, { method: 'GET' }),

  /** Department-wise daily onboarding (joiners per department) */
  getOnboarding: (month) => request(`/reports/onboarding?month=${encodeURIComponent(month)}`, { method: 'GET' }),

  /** Download a report as .xlsx (recorded in the audit trail). report = 'recruitment' | 'onboarding' */
  exportSheet: (report, month) =>
    requestFile('/reports/export', { method: 'POST', body: JSON.stringify({ report, month }) }),
};

/**
 * Employee Directory
 */
export const employeeAPI = {
  /** Company details only. @param {{search?, department?, status?: 'active'|'serving'|'inactive'|'all', limit?, offset?}} params */
  list: (params = {}) => {
    const query = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')
    ).toString();
    return request(`/employees${query ? `?${query}` : ''}`, { method: 'GET' });
  },

  /** One employee: company details plus personal details (CTC only if the role may see it) */
  get: (id) => request(`/employees/${id}`, { method: 'GET' }),

  create: (data) => request('/employees', { method: 'POST', body: JSON.stringify(data) }),

  update: (id, data) => request(`/employees/${id}`, { method: 'PUT', body: JSON.stringify(data) }),

  /** Teams this person leads, with who could take over each. */
  getLeadership: (id) => request(`/employees/${id}/leadership`, { method: 'GET' }),

  deactivate: (id, successors = {}) =>
    request(`/employees/${id}/deactivate`, { method: 'POST', body: JSON.stringify({ successors }) }),

  reactivate: (id) => request(`/employees/${id}/reactivate`, { method: 'POST' }),
};

export const lifecycleAPI = {
  joiners: () => request('/lifecycle/joiners', { method: 'GET' }),
};

export const attendanceAPI = {
  month: (month) => request(`/attendance?month=${encodeURIComponent(month)}`, { method: 'GET' }),
  mark: (data) => request('/attendance/mark', { method: 'PUT', body: JSON.stringify(data) }),
};

/**
 * Resignations and the Exit Interview.
 * Recording and changing a resignation needs "Resignations & exit clearance"; the interview itself
 * needs "Run exit interviews". The server enforces both.
 */
export const exitAPI = {
  /** HR records a resignation: { resignation_date, last_working_day } -> the employee's detail */
  record: (employeeId, data) =>
    request(`/employees/${employeeId}/exit`, { method: 'POST', body: JSON.stringify(data) }),

  /** Change the dates (only until the interview is started) -> the employee's detail */
  update: (employeeId, data) =>
    request(`/employees/${employeeId}/exit`, { method: 'PUT', body: JSON.stringify(data) }),

  /** The person is staying after all -> the employee's detail */
  withdraw: (employeeId) => request(`/employees/${employeeId}/exit/withdraw`, { method: 'POST' }),

  /** Questions, reasons and limits of the form */
  form: () => request('/exit-interviews/form', { method: 'GET' }),

  /** Start the interview (opens on the last working day) */
  start: (employeeProfileId) =>
    request('/exit-interviews', { method: 'POST', body: JSON.stringify({ employee_profile_id: employeeProfileId }) }),

  /** The interviews of one employee (no answers) */
  forEmployee: (employeeProfileId) =>
    request(`/exit-interviews?employee_profile_id=${encodeURIComponent(employeeProfileId)}`, { method: 'GET' }),

  get: (id) => request(`/exit-interviews/${encodeURIComponent(id)}`, { method: 'GET' }),

  /** Save the employee's answers so far (a draft) */
  saveAnswers: (id, employee) =>
    request(`/exit-interviews/${encodeURIComponent(id)}/answers`, { method: 'PUT', body: JSON.stringify({ employee }) }),

  /** The employee hands the form back */
  submit: (id, employee) =>
    request(`/exit-interviews/${encodeURIComponent(id)}/submit`, { method: 'POST', body: JSON.stringify({ employee }) }),

  /** HR's own password: opens HR's part (or just proves it is HR before leaving the screen) */
  unlock: (id, password) =>
    request(`/exit-interviews/${encodeURIComponent(id)}/unlock`, { method: 'POST', body: JSON.stringify({ password }) }),

  saveHr: (id, hr) =>
    request(`/exit-interviews/${encodeURIComponent(id)}/hr`, { method: 'PUT', body: JSON.stringify({ hr }) }),

  /** Lock the form for printing (HR's last entries are saved with it) */
  finalise: (id, hr) =>
    request(`/exit-interviews/${encodeURIComponent(id)}/finalise`, { method: 'POST', body: JSON.stringify({ hr }) }),

  /** Reopen a finalised form (needs "Resignations & exit clearance") */
  reopen: (id) => request(`/exit-interviews/${encodeURIComponent(id)}/reopen`, { method: 'POST' }),

  /** Throw away a draft that was started by mistake (HR's password) */
  cancel: (id, password) =>
    request(`/exit-interviews/${encodeURIComponent(id)}/cancel`, { method: 'POST', body: JSON.stringify({ password }) }),

  /** The filled form as a PDF -> { blob, filename } */
  pdf: (id) => requestFile(`/exit-interviews/${encodeURIComponent(id)}/pdf`, { method: 'POST' }),
};

/**
 * Executive Dashboard: live figures. Sections the role may not see come back as null.
 */
export const dashboardAPI = {
  get: () => request('/dashboard', { method: 'GET' }),
};

/**
 * Letters (internship / offer letters as PDFs). Needs the "Generate letters" permission.
 */
export const letterAPI = {
  /** Letter types with the details each one needs, plus whether the exact font is installed */
  templates: () => request('/letters/templates', { method: 'GET' }),

  /** Issue a letter: { template_key, employee_profile_id?, fields } -> its details (never the amount) */
  issue: (data) => request('/letters', { method: 'POST', body: JSON.stringify(data) }),

  /**
   * Save the letter and return its PDF in one request (faster Generate letter flow).
   * -> { blob, filename, letter: { id, title, exact_font, font_family } }
   */
  issueWithPdf: async (data) => {
    if (!getAuthToken()) {
      const error = new Error('Session expired or invalid. Please log in again.');
      error.status = 401;
      throw error;
    }
    const response = await fetch(`${API_BASE_URL}/letters/with-pdf`, {
      method: 'POST',
      headers: buildHeaders(true),
      body: JSON.stringify(data),
    });
    if (!response.ok) await handleResponse(response);
    const disposition = response.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="?([^";]+)"?/i);
    return {
      blob: await response.blob(),
      filename: match ? match[1] : null,
      letter: {
        id: Number(response.headers.get('X-Letter-Id')) || null,
        title: response.headers.get('X-Letter-Title') || '',
        exact_font: response.headers.get('X-Exact-Font') === '1',
        font_family: response.headers.get('X-Font-Family') || '',
      },
    };
  },

  /** The PDF of an issued letter -> { blob, filename } */
  pdf: (id) => requestFile(`/letters/${encodeURIComponent(id)}/pdf`, { method: 'POST' }),

  /** Letters already issued to one employee, newest first */
  forEmployee: (employeeProfileId) =>
    request(`/letters?employee_profile_id=${encodeURIComponent(employeeProfileId)}`, { method: 'GET' }),
};

/**
 * Assets — Phone/SIM + Other Asset handovers.
 */
export const assetsAPI = {
  list: (params = {}) => {
    const query = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')
    ).toString();
    return request(`/assets/handovers${query ? `?${query}` : ''}`, { method: 'GET' });
  },

  get: (id) => request(`/assets/handovers/${encodeURIComponent(id)}`, { method: 'GET' }),

  searchMobile: (q) =>
    request(`/assets/search-mobile?q=${encodeURIComponent(q)}`, { method: 'GET' }),

  createPhoneSim: (data) =>
    requestFile('/assets/phone-sim', { method: 'POST', body: JSON.stringify(data) }),

  createOther: (data) =>
    requestFile('/assets/other', { method: 'POST', body: JSON.stringify(data) }),

  updatePhoneSim: (id, data) =>
    requestFile(`/assets/handovers/${encodeURIComponent(id)}/phone-sim`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  updateOther: (id, data) =>
    requestFile(`/assets/handovers/${encodeURIComponent(id)}/other`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  markReturned: (id, data = {}) =>
    request(`/assets/handovers/${encodeURIComponent(id)}/return`, {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  remove: (id, clearDirectoryPhone = true) =>
    request(
      `/assets/handovers/${encodeURIComponent(id)}?clear_directory_phone=${clearDirectoryPhone ? 'true' : 'false'}`,
      { method: 'DELETE' },
    ),

  downloadForm: (id) =>
    requestFile(`/assets/handovers/${encodeURIComponent(id)}/form`, { method: 'POST' }),
};

/**
 * Recognition certificates (Best Employee / Best Performer). Needs Generate letters permission.
 */
export const certificateAPI = {
  types: () => request('/certificates/types', { method: 'GET' }),

  /** Fill the Word template and return PDF: { blob, filename, title } */
  generate: async ({ certificate_key, employee_profile_id, award_month }) => {
    if (!getAuthToken()) {
      const error = new Error('Session expired or invalid. Please log in again.');
      error.status = 401;
      throw error;
    }
    const response = await fetch(`${API_BASE_URL}/certificates/generate`, {
      method: 'POST',
      headers: buildHeaders(true),
      body: JSON.stringify({ certificate_key, employee_profile_id, award_month }),
    });
    if (!response.ok) await handleResponse(response);
    const disposition = response.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="?([^";]+)"?/i);
    return {
      blob: await response.blob(),
      filename: match ? match[1] : null,
      title: response.headers.get('X-Certificate-Title') || '',
    };
  },
};

export const annualAppraisalAPI = {
  me: () => request('/annual-appraisals/me', { method: 'GET' }),
  saveMe: (form, submit = false) =>
    request('/annual-appraisals/me', { method: 'PUT', body: JSON.stringify({ form, submit }) }),
  team: () => request('/annual-appraisals/team', { method: 'GET' }),
  person: (profileId) => request(`/annual-appraisals/people/${profileId}`, { method: 'GET' }),
  review: (profileId, form, submit = false) =>
    request(`/annual-appraisals/people/${profileId}/review`, {
      method: 'PUT',
      body: JSON.stringify({ form, submit }),
    }),
  finalize: (profileId, form) =>
    request(`/annual-appraisals/people/${profileId}/finalize`, {
      method: 'POST',
      body: JSON.stringify({ form, submit: true }),
    }),
  release: (profileId, released = true) =>
    request(`/annual-appraisals/people/${profileId}/release`, {
      method: 'POST',
      body: JSON.stringify({ released }),
    }),
  monitor: () => request('/annual-appraisals/monitor', { method: 'GET' }),
  setWindow: (payload) =>
    request('/annual-appraisals/window', { method: 'PUT', body: JSON.stringify(payload) }),
  releaseAll: () => request('/annual-appraisals/release-all', { method: 'POST' }),
};

export const probationAPI = {
  me: () => request('/probation/me', { method: 'GET' }),
  saveMe: (answers, submit = false) =>
    request('/probation/me', { method: 'PUT', body: JSON.stringify({ answers, submit }) }),
  dashboard: () => request('/probation/dashboard', { method: 'GET' }),
  directory: () => request('/probation/directory', { method: 'GET' }),
  onboard: (payload) => request('/probation/records', { method: 'POST', body: JSON.stringify(payload) }),
  update: (id, payload) =>
    request(`/probation/records/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  reviews: () => request('/probation/reviews', { method: 'GET' }),
  review: (id) => request(`/probation/reviews/${id}`, { method: 'GET' }),
  saveReview: (id, answers, submit = false) =>
    request(`/probation/reviews/${id}`, { method: 'PUT', body: JSON.stringify({ answers, submit }) }),
};

/**
 * Error handler utility
 */
export function getErrorMessage(error) {
  if (error.data?.detail) {
    return error.data.detail;
  }

  if (error.message) {
    return error.message;
  }

  return 'An error occurred. Please try again.';
}

/**
 * Handle 401 Unauthorized errors (token expired/invalid)
 */
export function setupAuthErrorHandler(onAuthError) {
  const originalFetch = window.fetch;

  window.fetch = async (...args) => {
    const response = await originalFetch(...args);

    if (response.status === 401) {
      // Token is invalid/expired
      localStorage.removeItem('authToken');
      localStorage.removeItem('userData');

      if (onAuthError) {
        onAuthError();
      }
    }

    return response;
  };
}
