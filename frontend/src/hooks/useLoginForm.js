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
        console.log(`[useLoginForm] Login completed in ${duration.toFixed(0)}ms`);

        // Extract session and user data
        const { session, user } = data;

        // Store in localStorage
        localStorage.setItem('authToken', session.access_token);
        localStorage.setItem('userData', JSON.stringify(user));

        if (formData.rememberMe) {
          localStorage.setItem('rememberMe', 'true');
        }

        console.log('[useLoginForm] Data stored in localStorage, calling onSuccess');
        
        // Pass auth payload to trigger AuthContext session sync & redirect
        onSuccess({
          access_token: session.access_token,
          user,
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
