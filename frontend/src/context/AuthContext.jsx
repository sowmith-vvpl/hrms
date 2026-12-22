import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { supabase } from '../lib/supabase';
import { toast } from '../components/ui';

/**
 * AuthContext - Manages Supabase authentication state
 * Stores token, user info, and provides auth utilities
 * 
 * Uses Supabase Auth for all authentication operations:
 * - signInWithPassword() for login
 * - getSession() for session restoration
 * - onAuthStateChange() for real-time auth state sync
 * - signOut() for logout
 */
const AuthContext = createContext(null);

/**
 * AuthProvider - Wraps app with authentication context
 * Handles Supabase session management and user data
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  /**
   * Initialize auth on mount
   * Restore Supabase session if available
   * Set up auth state listener for real-time updates
   */
  useEffect(() => {
    const initializeAuth = async () => {
      try {
        console.log('[AuthContext] Initializing Supabase Auth');
        
        // Get existing session from Supabase
        const { data: { session }, error: sessionError } = await supabase.auth.getSession();
        
        if (sessionError) {
          console.error('[AuthContext] Session error:', sessionError);
          setToken(null);
          setUser(null);
        } else if (session) {
          console.log('[AuthContext] Session restored from Supabase');
          setToken(session.access_token);
          setUser(session.user);
        } else {
          console.log('[AuthContext] No existing session');
          setToken(null);
          setUser(null);
        }
      } catch (err) {
        console.error('[AuthContext] Initialization error:', err);
        setToken(null);
        setUser(null);
      } finally {
        setIsLoading(false);
      }
    };

    initializeAuth();

    // Set up real-time auth state listener
    const { data: { subscription } } = supabase.auth.onAuthStateChange(
      async (event, session) => {
        console.log('[AuthContext] Auth state changed:', event);
        
        if (session) {
          setToken(session.access_token);
          setUser(session.user);
        } else {
          setToken(null);
          setUser(null);
        }
      }
    );

    // Cleanup subscription on unmount
    return () => {
      if (subscription) {
        subscription.unsubscribe();
      }
    };
  }, []);

  /**
   * login - Authenticate user with Supabase
   * Note: useLoginForm handles the actual Supabase sign-in
   * This method is kept for backwards compatibility
   * 
   * @param {string} email - User email
   * @param {string} password - User password
   * @returns {Promise<boolean>} - Success status
   */
  const login = useCallback(async (email, password) => {
    setError(null);

    try {
      console.log('[AuthContext] Logging in with Supabase');
      const startTime = performance.now();

      const { data, error: authError } = await supabase.auth.signInWithPassword({
        email,
        password,
      });

      if (authError) {
        throw new Error(authError.message);
      }

      const { session, user: supabaseUser } = data;
      const duration = performance.now() - startTime;
      console.log(`[AuthContext] Login completed in ${duration.toFixed(0)}ms`);

      // Session update will be handled by onAuthStateChange listener
      return true;
    } catch (err) {
      const message = err.message || 'Login error';
      setError(message);
      console.error('[AuthContext] Login error:', err);
      return false;
    }
  }, []);

  /**
   * setSession - Synchronize token and user into React state
   * This is typically called after Supabase auth succeeds
   * Note: Supabase's onAuthStateChange listener usually handles this automatically
   */
  const setSession = useCallback((accessToken, userData, rememberMe = false) => {
    setToken(accessToken);
    setUser(userData);
    setError(null);
    if (rememberMe) {
      localStorage.setItem('rememberMe', 'true');
    }
  }, []);

  /**
   * Logout - Sign out from Supabase and clear local state
   */
  const logout = useCallback(async () => {
    try {
      // Sign out from Supabase (fire-and-forget if fails)
      await supabase.auth.signOut().catch((err) => {
        console.warn('[AuthContext] Supabase signOut error:', err);
      });
    } catch (err) {
      console.error('[AuthContext] Logout error:', err);
    } finally {
      // Clear local state and localStorage
      localStorage.removeItem('authToken');
      localStorage.removeItem('userData');
      localStorage.removeItem('rememberMe');
      setToken(null);
      setUser(null);
      setError(null);
      console.log('[AuthContext] Logged out');
    }
  }, []);

  /**
   * changePassword - Update password via Supabase
   * 
   * @param {string} newPassword - New password
   * @returns {Promise<boolean>} - Success status
   */
  const changePassword = useCallback(async (newPassword) => {
    if (!token) {
      throw new Error('Not authenticated');
    }

    setError(null);

    try {
      const startTime = performance.now();
      console.log('[AuthContext] Updating password');

      const { error: updateError } = await supabase.auth.updateUser({
        password: newPassword,
      });

      if (updateError) {
        throw new Error(updateError.message);
      }

      const duration = performance.now() - startTime;
      console.log(`[AuthContext] Password changed in ${duration.toFixed(0)}ms`);

      return true;
    } catch (err) {
      const message = err.message || 'Password change error';
      setError(message);
      console.error('[AuthContext] Password change error:', message);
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
