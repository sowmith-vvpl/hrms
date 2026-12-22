import { useState, useCallback } from 'react';
import optimizedAPI from '../services/optimizedApi';

export const useLoginForm = (onSuccess) => {
  const [formData, setFormData] = useState({
    username: '',
    password: '',
    rememberMe: false,
  });

  const [errors, setErrors] = useState({});
  const [isLoading, setIsLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  // Validate email/username format
  const isValidEmailOrUsername = useCallback((value) => {
    // Check if it's a valid email
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (emailRegex.test(value)) return true;
    
    // Check if it's a valid username (alphanumeric, dots, hyphens, underscores)
    const usernameRegex = /^[a-zA-Z0-9._-]+$/;
    return usernameRegex.test(value) && value.length >= 3;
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
      newErrors.username = 'Email or username is required';
    } else if (!isValidEmailOrUsername(formData.username)) {
      newErrors.username = 'Please enter a valid email or username';
    }

    if (!formData.password.trim()) {
      newErrors.password = 'Password is required';
    } else if (formData.password.length < 6) {
      newErrors.password = 'Password must be at least 6 characters';
    }

    return newErrors;
  }, [formData, isValidEmailOrUsername]);

  // Handle submit - uses optimizedAPI for real authentication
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
        console.log('[useLoginForm] Calling optimizedAPI.login()');

        // Call optimized API for real authentication
        const response = await optimizedAPI.login(formData.username, formData.password);

        const duration = performance.now() - startTime;
        console.log(`[useLoginForm] Login completed in ${duration.toFixed(0)}ms`);

        // Extract token and user data
        const { access_token, user } = response;

        // Store in localStorage FIRST (important!)
        localStorage.setItem('authToken', access_token);
        localStorage.setItem('userData', JSON.stringify(user));

        if (formData.rememberMe) {
          localStorage.setItem('rememberMe', 'true');
        }

        console.log('[useLoginForm] Data stored in localStorage, calling onSuccess');
        
        // Don't invalidate cache here - let the app handle it
        // Pass auth payload to trigger AuthContext session sync & redirect
        onSuccess({
          access_token,
          user,
          rememberMe: formData.rememberMe,
        });
      } catch (error) {
        const message = error.message || 'Login failed. Please try again.';
        console.error('[useLoginForm] Login error:', error);

        // Parse error message for better UX
        if (message.includes('401') || message.includes('Invalid') || message.includes('not found')) {
          setErrors({ username: 'Invalid username or password' });
        } else if (message.includes('500')) {
          setErrors({ form: 'Server error. Please try again.' });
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
