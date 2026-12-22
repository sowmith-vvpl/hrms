import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { usePermission } from './PermissionContext';
import {
  BUSINESS_UNIT_LABELS,
  BUSINESS_UNIT_STORAGE_KEY,
  OPERATIONS,
  TECH,
  normalizeBusinessUnit,
} from '../data/businessUnit';
import { BUSINESS_UNIT_MODULE } from '../data/specialPermissions';

const BusinessUnitContext = createContext(null);

function readStored() {
  try {
    return normalizeBusinessUnit(localStorage.getItem(BUSINESS_UNIT_STORAGE_KEY));
  } catch {
    return null;
  }
}

export function BusinessUnitProvider({ children }) {
  const { hasPermission, isLoading } = usePermission();
  const canOps = hasPermission(BUSINESS_UNIT_MODULE, 'operations');
  const canTech = hasPermission(BUSINESS_UNIT_MODULE, 'tech');
  const canSwitch = canOps && canTech;

  const allowed = useMemo(() => {
    const list = [];
    if (canOps) list.push(OPERATIONS);
    if (canTech) list.push(TECH);
    return list;
  }, [canOps, canTech]);

  const [active, setActiveState] = useState(() => readStored() || OPERATIONS);

  useEffect(() => {
    if (isLoading) return;
    if (allowed.length === 0) return;
    setActiveState((prev) => {
      const stored = readStored();
      const prefer = stored && allowed.includes(stored) ? stored : prev;
      if (prefer && allowed.includes(prefer)) return prefer;
      return allowed[0];
    });
  }, [allowed, isLoading]);

  const setActive = useCallback(
    (next) => {
      const unit = normalizeBusinessUnit(next);
      if (!unit || !allowed.includes(unit)) return;
      setActiveState(unit);
      try {
        localStorage.setItem(BUSINESS_UNIT_STORAGE_KEY, unit);
      } catch {
        /* ignore */
      }
    },
    [allowed],
  );

  const value = useMemo(
    () => ({
      active,
      setActive,
      canOps,
      canTech,
      canSwitch,
      allowed,
      label: BUSINESS_UNIT_LABELS[active] || 'Operations',
      ready: !isLoading,
    }),
    [active, setActive, canOps, canTech, canSwitch, allowed, isLoading],
  );

  return <BusinessUnitContext.Provider value={value}>{children}</BusinessUnitContext.Provider>;
}

export function useBusinessUnit() {
  const ctx = useContext(BusinessUnitContext);
  if (!ctx) {
    return {
      active: OPERATIONS,
      setActive: () => {},
      canOps: false,
      canTech: false,
      canSwitch: false,
      allowed: [],
      label: 'Operations',
      ready: false,
    };
  }
  return ctx;
}

export { BusinessUnitContext };
