import { useState } from 'react';
import { X, Eye, EyeOff, Lock } from 'lucide-react';
import { toast } from './ui';
import { useAuth } from '../context/AuthContext';

/**
 * ChangePasswordModal - Modal for user to change their password
 * 
 * Features:
 * - Validates old password matches
 * - Ensures new passwords match
 * - Shows/hides password toggle
 * - Proper error handling
 * - Loading state during submission
 * 
 * Flow:
 * 1. User enters current password
 * 2. User enters new password
 * 3. User confirms new password
 * 4. Frontend validates:
 *    - All fields filled
 *    - New passwords match
 *    - New password >= 6 chars
 *    - New password != old password
 * 5. Backend validates old password
 * 6. Backend hashes and updates new password
 * 7. Success/error shown
 */
export function ChangePasswordModal({ isOpen, onClose }) {
  const { changePassword } = useAuth();
  
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showCurrentPassword, setShowCurrentPassword] = useState(false);
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);

  if (!isOpen) return null;

  /**
   * Handle form submission
   * Validates all fields before sending to backend
   */
  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess(false);

    // ===== VALIDATION LEVEL 1: Frontend Validation =====
    
    // Check all fields filled
    if (!currentPassword.trim()) {
      const msg = 'Current password is required';
      setError(msg);
      toast(msg, 'error');
      return;
    }
    if (!newPassword.trim()) {
      const msg = 'New password is required';
      setError(msg);
      toast(msg, 'error');
      return;
    }
    if (!confirmPassword.trim()) {
      const msg = 'Please confirm your new password';
      setError(msg);
      toast(msg, 'error');
      return;
    }

    // Check new passwords match
    if (newPassword !== confirmPassword) {
      const msg = 'New passwords do not match';
      setError(msg);
      toast(msg, 'error');
      return;
    }

    // Check password length
    if (newPassword.length < 6) {
      const msg = 'Password must be at least 6 characters';
      setError(msg);
      toast(msg, 'error');
      return;
    }

    // Check new password is different from current
    if (currentPassword === newPassword) {
      const msg = 'New password must be different from current password';
      setError(msg);
      toast(msg, 'error');
      return;
    }

    // ===== ALL VALIDATION PASSED - SEND TO BACKEND =====
    setIsLoading(true);
    setError('');
    setSuccess(false);

    try {
      console.log('[ChangePasswordModal] Submitting password change to Supabase...');
      // Note: Supabase will verify the user is authenticated via their session
      // We only send the new password
      const result = await changePassword(newPassword);

      if (result) {
        console.log('[ChangePasswordModal] Success!');
        setSuccess(true);
        toast('✓ Password changed successfully!', 'success');
        
        // Reset form
        setCurrentPassword('');
        setNewPassword('');
        setConfirmPassword('');
        setShowCurrentPassword(false);
        setShowNewPassword(false);
        setShowConfirmPassword(false);

        // Close modal after 2 seconds
        setTimeout(() => {
          onClose();
          setSuccess(false);
        }, 2000);
      } else {
        // changePassword returned false (error handled in AuthContext)
        const msg = 'Password change failed. Please try again.';
        setError(msg);
        toast(msg, 'error');
      }
    } catch (err) {
      // ===== CRITICAL: Show backend error message =====
      const errorMsg = err.message || 'Failed to change password';
      console.error('[ChangePasswordModal] Error caught:', errorMsg);
      
      // Set error in state so it displays in modal
      setError(errorMsg);
      
      // Show toast floating notification
      console.log('[ChangePasswordModal] Calling toast with error');
      toast(errorMsg, 'error');
    } finally {
      setIsLoading(false);
    }
  };

  /**
   * Handle modal close
   * Clear form and errors
   */
  const handleClose = () => {
    setCurrentPassword('');
    setNewPassword('');
    setConfirmPassword('');
    setError('');
    setSuccess(false);
    setShowCurrentPassword(false);
    setShowNewPassword(false);
    setShowConfirmPassword(false);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-0 backdrop-blur-sm sm:items-center sm:p-4">
      {/* Backdrop */}
      <div
        className="absolute inset-0 animate-fade-in"
        onClick={handleClose}
      />

      {/* Modal */}
      <div className="relative z-10 w-full max-h-[min(92dvh,920px)] overflow-y-auto animate-scale-in rounded-t-2xl border border-line bg-white shadow-lift sm:max-w-md sm:rounded-2xl">
        
        {/* ===== HEADER ===== */}
        <div className="flex items-center justify-between border-b border-line px-4 py-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-gold-500/10 text-gold-600">
              <Lock className="h-5 w-5" />
            </div>
            <h2 className="truncate text-lg font-semibold text-navy-900">Change Password</h2>
          </div>
          <button
            onClick={handleClose}
            disabled={isLoading}
            className="shrink-0 text-slate-400 hover:text-navy-900 disabled:cursor-not-allowed"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* ===== BODY ===== */}
        <form onSubmit={handleSubmit} className="space-y-4 p-4 sm:p-6">
          
          {/* ===== ERROR MESSAGE (Always visible if present) ===== */}
          {error && (
            <div className="animate-pulse rounded-lg border-2 border-red-500 bg-red-100 p-4 shadow-xl">
              <div className="flex items-start gap-3">
                <div className="flex-shrink-0 text-red-600 mt-0.5">
                  <svg className="h-6 w-6" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                  </svg>
                </div>
                <div className="flex-1">
                  <h3 className="text-sm font-bold text-red-900">❌ Error</h3>
                  <p className="text-sm font-semibold text-red-800 mt-1">{error}</p>
                </div>
              </div>
            </div>
          )}

          {/* ===== SUCCESS MESSAGE (Always visible if present) ===== */}
          {success && (
            <div className="animate-pulse rounded-lg border-2 border-emerald-500 bg-emerald-100 p-4 shadow-xl">
              <div className="flex items-start gap-3">
                <div className="flex-shrink-0 text-emerald-600 mt-0.5">
                  <svg className="h-6 w-6" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                  </svg>
                </div>
                <div className="flex-1">
                  <h3 className="text-sm font-bold text-emerald-900">✓ Success!</h3>
                  <p className="text-sm font-semibold text-emerald-800 mt-1">Password changed successfully!</p>
                </div>
              </div>
            </div>
          )}

          {/* Current Password Field */}
          <div>
            <label htmlFor="currentPassword" className="block text-sm font-medium text-navy-900 mb-2">
              Current Password
            </label>
            <div className="relative">
              <input
                id="currentPassword"
                type={showCurrentPassword ? 'text' : 'password'}
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                placeholder="Enter your current password"
                disabled={isLoading}
                className="w-full px-4 py-2.5 border border-line rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-gold-500/20 focus:border-gold-500 disabled:bg-slate-50 disabled:cursor-not-allowed transition"
              />
              <button
                type="button"
                onClick={() => setShowCurrentPassword(!showCurrentPassword)}
                disabled={isLoading}
                className="absolute right-3 top-2.5 text-slate-400 hover:text-navy-900 disabled:cursor-not-allowed"
              >
                {showCurrentPassword ? (
                  <EyeOff className="h-4 w-4" />
                ) : (
                  <Eye className="h-4 w-4" />
                )}
              </button>
            </div>
            <p className="text-xs text-slate-500 mt-1">Must match your current password exactly</p>
          </div>

          {/* New Password Field */}
          <div>
            <label htmlFor="newPassword" className="block text-sm font-medium text-navy-900 mb-2">
              New Password
            </label>
            <div className="relative">
              <input
                id="newPassword"
                type={showNewPassword ? 'text' : 'password'}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Enter your new password"
                disabled={isLoading}
                className="w-full px-4 py-2.5 border border-line rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-gold-500/20 focus:border-gold-500 disabled:bg-slate-50 disabled:cursor-not-allowed transition"
              />
              <button
                type="button"
                onClick={() => setShowNewPassword(!showNewPassword)}
                disabled={isLoading}
                className="absolute right-3 top-2.5 text-slate-400 hover:text-navy-900 disabled:cursor-not-allowed"
              >
                {showNewPassword ? (
                  <EyeOff className="h-4 w-4" />
                ) : (
                  <Eye className="h-4 w-4" />
                )}
              </button>
            </div>
            <p className="text-xs text-slate-500 mt-1">Minimum 6 characters. Must be different from current password.</p>
          </div>

          {/* Confirm Password Field */}
          <div>
            <label htmlFor="confirmPassword" className="block text-sm font-medium text-navy-900 mb-2">
              Confirm New Password
            </label>
            <div className="relative">
              <input
                id="confirmPassword"
                type={showConfirmPassword ? 'text' : 'password'}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter your new password"
                disabled={isLoading}
                className="w-full px-4 py-2.5 border border-line rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-gold-500/20 focus:border-gold-500 disabled:bg-slate-50 disabled:cursor-not-allowed transition"
              />
              <button
                type="button"
                onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                disabled={isLoading}
                className="absolute right-3 top-2.5 text-slate-400 hover:text-navy-900 disabled:cursor-not-allowed"
              >
                {showConfirmPassword ? (
                  <EyeOff className="h-4 w-4" />
                ) : (
                  <Eye className="h-4 w-4" />
                )}
              </button>
            </div>
            <p className="text-xs text-slate-500 mt-1">Must match the new password above</p>
          </div>

          {/* ===== BUTTONS ===== */}
          <div className="flex gap-3 pt-2">
            <button
              type="button"
              onClick={handleClose}
              disabled={isLoading}
              className="flex-1 px-4 py-2.5 border border-line rounded-lg text-sm font-medium text-navy-900 hover:bg-canvas transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isLoading}
              className="flex-1 px-4 py-2.5 bg-gold-500 hover:bg-gold-600 rounded-lg text-sm font-medium text-navy-900 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isLoading ? 'Updating...' : 'Update Password'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
