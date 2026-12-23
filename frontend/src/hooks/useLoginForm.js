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
  const [loginMode, setLoginMode] = useState('backend'); // 'backend' or 'supabase'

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
      newErrors.username = 'Email or username is required';
    }

    if (!formData.password.trim()) {
      newErrors.password = 'Password is required';
    } else if (formData.password.length < 6) {
      newErrors.password = 'Password must be at least 6 characters';
    }

    return newErrors;
  }, [formData]);

  // Backend login (direct to FastAPI)
  const handleBackendLogin = useCallback(async () => {
    console.log('[useLoginForm] Signing in with backend...');
    
    try {
      const response = await fetch(
        `${import.meta.env.VITE_API_BASE_URL}/auth/login`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            username: formData.username,
            password: formData.password,
          }),
        }
      );

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Invalid credentials');
      }

      const data = await response.json();
      console.log('[useLoginForm] Backend login successful');

      // Store tokens and user data
      localStorage.setItem('authToken', data.access_token);
      localStorage.setItem('userData', JSON.stringify(data.user));

      if (formData.rememberMe) {
        localStorage.setItem('rememberMe', 'true');
      }

      onSuccess({
        access_token: data.access_token,
        user: data.user,
        rememberMe: formData.rememberMe,
      });
    } catch (error) {
      console.error('[useLoginForm] Backend login error:', error);
      throw error;
    }
  }, [formData, onSuccess]);

  // Handle submit - routes to correct login method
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
        if (loginMode === 'backend') {
          await handleBackendLogin();
        } else {
          // Supabase mode - requires email format
          if (!formData.username.includes('@')) {
            setErrors({ username: 'Supabase login requires a valid email address' });
            setIsLoading(false);
            return;
          }

          console.log('[useLoginForm] Signing in with Supabase');
          const startTime = performance.now();

          const { data, error } = await supabase.auth.signInWithPassword({
            email: formData.username,
            password: formData.password,
          });

          if (error) {
            throw new Error(error.message);
          }

          const duration = performance.now() - startTime;
          console.log(`[useLoginForm] Supabase login completed in ${duration.toFixed(0)}ms`);

          const { session, user } = data;

          console.log('[useLoginForm] Syncing with backend...');
          const syncStartTime = performance.now();
          
          const syncResponse = await fetch(
            `${import.meta.env.VITE_API_BASE_URL}/auth/sync-supabase`,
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

          const { access_token: backendToken, user: backendUser } = syncData;

          localStorage.setItem('authToken', backendToken);
          localStorage.setItem('userData', JSON.stringify(backendUser));
          localStorage.setItem('supabaseToken', session.access_token);

          if (formData.rememberMe) {
            localStorage.setItem('rememberMe', 'true');
          }

          console.log('[useLoginForm] Data stored in localStorage, calling onSuccess');
          
          onSuccess({
            access_token: backendToken,
            user: backendUser,
            rememberMe: formData.rememberMe,
          });
        }
      } catch (error) {
        const message = error.message || 'Login failed. Please try again.';
        console.error('[useLoginForm] Login error:', error);

        if (message.includes('Invalid') || message.includes('not found') || message.includes('credentials')) {
          setErrors({ username: 'Invalid email/username or password' });
        } else if (message.includes('disabled')) {
          setErrors({ form: 'This account has been disabled' });
        } else {
          setErrors({ form: message });
        }
      } finally {
        setIsLoading(false);
      }
    },
    [formData, validateForm, loginMode, handleBackendLogin, onSuccess]
  );

  return {
    formData,
    errors,
    isLoading,
    showPassword,
    setShowPassword,
    handleChange,
    handleSubmit,
    loginMode,
    setLoginMode,
    isFormValid: formData.username && formData.password && !Object.keys(errors).length,
  };
};
