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

  // Validate email format (Supabase requires email)
  const isValidEmail = useCallback((value) => {
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    return emailRegex.test(value);
  }, []);

  // Update form field
  const handleChange = useCallback((e) => {
    const { name, value, type, checked } = e.target;
    setFormData((prev) => ({
      ...prev,
      [name]: type === 'checkbox' ? checked : value,
    }));
    // Clear error for this field when user starts typing
    if (errors[name]) {
      setErrors((prev) => ({
        ...prev,
        [name]: '',
      }));
    }
  }, [errors]);

  // Validate form
  const validateForm = useCallback(() => {
    const newErrors = {};

    if (!formData.username.trim()) {
      newErrors.username = 'Email is required';
    } else if (!isValidEmail(formData.username)) {
      newErrors.username = 'Please enter a valid email address';
    }

    if (!formData.password.trim()) {
      newErrors.password = 'Password is required';
    } else if (formData.password.length < 6) {
      newErrors.password = 'Password must be at least 6 characters';
    }

    return newErrors;
  }, [formData, isValidEmail]);

  // Handle submit - uses Supabase Auth
  const handleSubmit = useCallback(
    async (e) => {
      e.preventDefault();
      setIsLoading(true);
      setErrors({});

      // Validate form
      const newErrors = validateForm();
      if (Object.keys(newErrors).length > 0) {
        setErrors(newErrors);
        setIsLoading(false);
        return;
      }

      try {
        const startTime = performance.now();
        console.log('[useLoginForm] Signing in with Supabase');

        // Call Supabase Auth
        const { data, error } = await supabase.auth.signInWithPassword({
          email: formData.username,
          password: formData.password,
        });

        if (error) {
          throw new Error(error.message);
        }

        const duration = performance.now() - startTime;
        console.log(`[useLoginForm] Supabase login completed in ${duration.toFixed(0)}ms`);

        // Extract session and user data
        const { session, user } = data;

        // Now sync with backend to get backend JWT
        console.log('[useLoginForm] Syncing with backend...');
        const syncStartTime = performance.now();
        
        const syncResponse = await fetch(
          `${import.meta.env.VITE_API_BASE_URL}/api/auth/sync-supabase`,
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
            },
            body: JSON.stringify({
              email: user.email,
              full_name: user.user_metadata?.full_name || user.email.split('@')[0],
              supabase_user_id: user.id,
            }),
          }
        );

        if (!syncResponse.ok) {
          throw new Error('Failed to sync with backend');
        }

        const syncData = await syncResponse.json();
        const syncDuration = performance.now() - syncStartTime;
        console.log(`[useLoginForm] Backend sync completed in ${syncDuration.toFixed(0)}ms`);

        // Extract backend token and user
        const { access_token: backendToken, user: backendUser } = syncData;

        // Store in localStorage
        localStorage.setItem('authToken', backendToken);
        localStorage.setItem('userData', JSON.stringify(backendUser));
        localStorage.setItem('supabaseToken', session.access_token); // Store Supabase token too for reference

        if (formData.rememberMe) {
          localStorage.setItem('rememberMe', 'true');
        }

        console.log('[useLoginForm] Data stored in localStorage, calling onSuccess');
        
        // Pass auth payload to trigger AuthContext session sync & redirect
        onSuccess({
          access_token: backendToken,
          user: backendUser,
          rememberMe: formData.rememberMe,
        });
      } catch (error) {
        const message = error.message || 'Login failed. Please try again.';
        console.error('[useLoginForm] Login error:', error);

        // Parse error message for better UX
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
