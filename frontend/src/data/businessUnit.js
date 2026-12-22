/** Mirrors backend/app/core/business_unit.py */
export const OPERATIONS = 'operations';
export const TECH = 'tech';
export const BOTH = 'both';
export const BUSINESS_UNITS = [OPERATIONS, TECH];
/** Department scope — may be shared across Ops and Tech */
export const DEPARTMENT_UNITS = [OPERATIONS, TECH, BOTH];
export const BUSINESS_UNIT_STORAGE_KEY = 'hrms.activeBusinessUnit';
export const BUSINESS_UNIT_HEADER = 'X-Business-Unit';

export const BUSINESS_UNIT_LABELS = {
  [OPERATIONS]: 'Operations',
  [TECH]: 'Tech',
  [BOTH]: 'Both',
};

export function normalizeBusinessUnit(value) {
  const key = String(value || '').trim().toLowerCase();
  return BUSINESS_UNITS.includes(key) ? key : null;
}

export function normalizeDepartmentUnit(value) {
  const key = String(value || '').trim().toLowerCase();
  return DEPARTMENT_UNITS.includes(key) ? key : null;
}
