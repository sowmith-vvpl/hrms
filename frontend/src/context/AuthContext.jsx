import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import optimizedAPI from '../services/optimizedApi';
import { authAPI, clearApiCache } from '../services/api';
import { toast } from '../components/ui';

/**
 * Read the "exp" claim (ms since epoch) from a JWT without verifying it.
 */
function getTokenExpiry(jwtToken) {
  try {
    const payload = jwtToken.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    const { exp } = JSON.parse(atob(payload));
    return typeof exp === 'number' ? exp * 1000 : null;
  } catch {
    return null;
  }
}

/**
 * AuthContext - Manages JWT authentication state
 * Stores token, user info, and provides auth utilities
 * 
 * Uses optimizedAPI for all authentication calls to ensure:
 * - Sub-200ms local responses via caching
 * - Sub-500ms cloud responses via request deduplication
 * - Zero multi-threading delays
 */
const AuthContext = createContext(null);

/**
 * AuthProvider - Wraps app with authentication context
 * Handles token storage, validation, and user data
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  /**
   * Initialize auth on mount
   * Check for existing token and validate it
   * Handles connection errors gracefully
   */
  useEffect(() => {
    const initializeAuth = async () => {
      try {
        const storedToken = localStorage.getItem('authToken');
        const storedUser = localStorage.getItem('userData');
        
        if (storedToken && storedUser) {
          const expiresAt = getTokenExpiry(storedToken);
          if (expiresAt && expiresAt <= Date.now()) {
            localStorage.removeItem('authToken');
            localStorage.removeItem('userData');
            setToken(null);
            setUser(null);
          } else {
            // Paint the signed-in shell from the saved session, then confirm it with the API.
            let parsedUser = null;
            try {
              parsedUser = JSON.parse(storedUser);
            } catch {
              parsedUser = null;
            }
            if (parsedUser) {
              setToken(storedToken);
              setUser(parsedUser);
              setIsLoading(false);
            }
            try {
              const userData = await optimizedAPI.getMe();
              setToken(storedToken);
              setUser(userData);
              localStorage.setItem('userData', JSON.stringify(userData));
            } catch (fetchErr) {
              const message = fetchErr.message || '';
              const rejected = fetchErr.status === 401 || /HTTP 401|Invalid token|Session expired/i.test(message);
              if (rejected || !parsedUser) {
                localStorage.removeItem('authToken');
                localStorage.removeItem('userData');
                setToken(null);
                setUser(null);
              }
            }
          }
        }
      } catch (err) {
        console.error('[AuthContext] Initialization error:', err);
        // Graceful fallback - show login screen
      } finally {
        setIsLoading(false);
      }
    };

    initializeAuth();
  }, []);

  /**
   * Login - Authenticate user and store token
   * Uses optimizedAPI for immediate response with caching
   * 
   * @param {string} username - User username
   * @param {string} password - User password
   * @returns {Promise<boolean>} - Success status
   */
  const login = useCallback(async (username, password) => {
    setError(null);

    try {
      console.log('[AuthContext] Logging in with optimizedAPI...');
      const startTime = performance.now();

      const response = await optimizedAPI.login(username, password);
      const { access_token, user: userData } = response;

      const duration = performance.now() - startTime;
      console.log(`[AuthContext] Login completed in ${duration.toFixed(0)}ms`);

      // Store token and user data
      localStorage.setItem('authToken', access_token);
      localStorage.setItem('userData', JSON.stringify(userData));

      setToken(access_token);
      setUser(userData);

      return true;
    } catch (err) {
      const message = err.message || 'Login error';
      setError(message);
      console.error('[AuthContext] Login error:', err);
      return false;
    }
  }, []);

  /**
   * Register - Create new user account
   * @param {Object} data - Registration data
   * @returns {Promise<boolean>} - Success status
   */
  const register = useCallback(async (data) => {
    setError(null);

    try {
      const response = await optimizedAPI.register(data);
      const { access_token, user: userData } = response;

      // Store token and user data
      localStorage.setItem('authToken', access_token);
      localStorage.setItem('userData', JSON.stringify(userData));

      setToken(access_token);
      setUser(userData);

      return true;
    } catch (err) {
      const message = err.message || 'Registration error';
      setError(message);
      console.error('[AuthContext] Register error:', err);
      return false;
    }
  }, []);

  /**
   * setSession - Synchronize token and user into React state & localStorage
   * Used after login completes so AuthContext updates without unmounting Login during submit.
   */
  const setSession = useCallback((accessToken, userData, rememberMe = false) => {
    localStorage.setItem('authToken', accessToken);
    localStorage.setItem('userData', JSON.stringify(userData));
    if (rememberMe) {
      localStorage.setItem('rememberMe', 'true');
    }
    setToken(accessToken);
    setUser(userData);
    setError(null);
    clearApiCache();
  }, []);

  /**
   * Logout - Clear authentication
   */
  const logout = useCallback(() => {
    // Fire-and-forget: sign-out must never wait on (or fail because of) the backend
    if (localStorage.getItem('authToken')) {
      authAPI.logout().catch(() => {});
    }

    localStorage.removeItem('authToken');
    localStorage.removeItem('userData');
    localStorage.removeItem('rememberMe');
    setToken(null);
    setUser(null);
    setError(null);
    
    // Clear all caches on logout
    optimizedAPI.invalidateAll();
    clearApiCache();
  }, []);

  /**
   * Sign out automatically when the token expires, so the UI matches the
   * backend (which records SESSION_EXPIRED at the same moment).
   */
  useEffect(() => {
    if (!token) return undefined;
    const expiresAt = getTokenExpiry(token);
    if (!expiresAt) return undefined;

    const timer = setTimeout(() => {
      toast('Your session expired. Please sign in again.', 'error');
      logout();
    }, Math.max(expiresAt - Date.now(), 0));

    return () => clearTimeout(timer);
  }, [token, logout]);

  /**
   * changePassword - Update user password
   * Uses optimizedAPI for consistent performance
   * 
   * @param {string} oldPassword - Current password
   * @param {string} newPassword - New password
   * @returns {Promise<boolean>} - Success status (throws on error)
   */
  const changePassword = useCallback(async (oldPassword, newPassword) => {
    if (!token) {
      throw new Error('Not authenticated');
    }

    setError(null);

    try {
      const startTime = performance.now();

      // This will throw if backend returns error
      const result = await optimizedAPI.changePassword(oldPassword, newPassword);

      const duration = performance.now() - startTime;
      console.log(`[AuthContext] Password changed in ${duration.toFixed(0)}ms`);

      return true;
    } catch (err) {
      const message = err.message || 'Password change error';
      setError(message);
      console.error('[AuthContext] Password change error:', message);
      
      // Re-throw so component can catch and display
      throw err;
    }
  }, [token]);

  /**
   * isAuthenticated - Check if user is logged in
   */
  const isAuthenticated = !!token && !!user;

  /**
   * hasRole - Check if user has specific role
   * @param {string} role - Role to check
   */
  const hasRole = useCallback((role) => {
    return user?.role === role;
  }, [user]);

  /**
   * isSuperAdmin - Check if user is Super Admin
   */
  const isSuperAdmin = useCallback(() => {
    return user?.role === 'Super Admin';
  }, [user]);

  const value = {
    // State
    user,
    token,
    isLoading,
    error,
    isAuthenticated,

    // Methods
    login,
    register,
    logout,
    setSession,
    changePassword,
    hasRole,
    isSuperAdmin,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/**
 * useAuth - Hook to use auth context
 * @throws {Error} If used outside AuthProvider
 */
export function useAuth() {
  const context = useContext(AuthContext);

  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }

  return context;
}
