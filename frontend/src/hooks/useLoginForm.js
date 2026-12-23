import { useState, useCallback } from 'react';
import { supabase } from '../lib/supabase';

export const useLoginForm = (onSuccess) => {
  const [formData, setFormData] = useState({
    username: '',
    password: '',
    rememberMe: false,
  });

  const [errors, setErrors] = useState({});
  const [isLoading, setIsLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  const handleChange = useCallback((e) => {
    const { name, value, type, checked } = e.target;
    setFormData((prev) => ({
      ...prev,
      [name]: type === 'checkbox' ? checked : value,
    }));
    if (errors[name]) {
      setErrors((prev) => ({
        ...prev,
        [name]: '',
      }));
    }
  }, [errors]);

  const validateForm = useCallback(() => {
    const newErrors = {};

    if (!formData.username.trim()) {
      newErrors.username = 'Email is required';
    }

    if (!formData.password.trim()) {
      newErrors.password = 'Password is required';
    }

    return newErrors;
  }, [formData]);

  const handleSubmit = useCallback(
    async (e) => {
      e.preventDefault();
      setIsLoading(true);
      setErrors({});

      const newErrors = validateForm();
      if (Object.keys(newErrors).length > 0) {
        setErrors(newErrors);
        setIsLoading(false);
        return;
      }

      try {
        console.log('[useLoginForm] Starting Supabase authentication...');
        const startTime = performance.now();

        // Step 1: Authenticate with Supabase
        const { data, error } = await supabase.auth.signInWithPassword({
          email: formData.username,
          password: formData.password,
        });

        if (error) {
          throw new Error(error.message);
        }

        const supabaseTime = performance.now() - startTime;
        console.log(`[useLoginForm] Supabase auth completed in ${supabaseTime.toFixed(0)}ms`);

        const { session, user } = data;

        // Step 2: Sync with backend to get backend JWT and permissions
        console.log('[useLoginForm] Syncing with backend...');
        const syncStartTime = performance.now();

        const syncResponse = await fetch(
          `${import.meta.env.VITE_API_BASE_URL}/auth/sync-supabase`,
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'Authorization': `Bearer ${session.access_token}`,
            },
            body: JSON.stringify({
              email: user.email,
              full_name: user.user_metadata?.full_name || user.email.split('@')[0],
              supabase_user_id: user.id,
            }),
          }
        );

        if (!syncResponse.ok) {
          const errorData = await syncResponse.json().catch(() => ({}));
          throw new Error(errorData.detail || 'Failed to sync with backend');
        }

        const syncData = await syncResponse.json();
        const syncTime = performance.now() - syncStartTime;
        console.log(`[useLoginForm] Backend sync completed in ${syncTime.toFixed(0)}ms`);

        const { access_token: backendToken, user: backendUser } = syncData;

        // Step 3: Store tokens and user data
        localStorage.setItem('authToken', backendToken);
        localStorage.setItem('userData', JSON.stringify(backendUser));
        localStorage.setItem('supabaseToken', session.access_token);

        if (formData.rememberMe) {
          localStorage.setItem('rememberMe', 'true');
        }

        console.log('[useLoginForm] Authentication complete, calling onSuccess');

        onSuccess({
          access_token: backendToken,
          user: backendUser,
          rememberMe: formData.rememberMe,
        });
      } catch (error) {
        const message = error.message || 'Login failed. Please try again.';
        console.error('[useLoginForm] Login error:', error);

        if (message.includes('Invalid') || message.includes('not found') || message.includes('credentials')) {
          setErrors({ username: 'Invalid email or password' });
        } else if (message.includes('disabled')) {
          setErrors({ form: 'This account has been disabled' });
        } else {
          setErrors({ form: message });
        }
      } finally {
        setIsLoading(false);
      }
    },
    [formData, validateForm, onSuccess]
  );

  return {
    formData,
    errors,
    isLoading,
    showPassword,
    setShowPassword,
    handleChange,
    handleSubmit,
    isFormValid: formData.username && formData.password && !Object.keys(errors).length,
  };
};
