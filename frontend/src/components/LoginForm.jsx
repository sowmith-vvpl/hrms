import React from 'react';
import { Mail, Lock, Eye, EyeOff, Loader } from 'lucide-react';
import { useLoginForm } from '../hooks/useLoginForm';

export function LoginForm({ onLoginSuccess }) {
  const {
    formData,
    errors,
    isLoading,
    showPassword,
    setShowPassword,
    handleChange,
    handleSubmit,
    loginMode,
    setLoginMode,
  } = useLoginForm(onLoginSuccess);

  return (
    <div className="relative flex min-h-dvh w-full max-w-full flex-col overflow-x-clip p-4 lg:min-h-screen lg:w-1/2 lg:items-center lg:justify-center lg:p-12">
      {/* Background glass effect */}
      <div className="absolute inset-0 bg-gradient-to-br from-white/50 via-white/30 to-white/10 backdrop-blur-xl" />
      <div className="absolute inset-0 bg-white/20 backdrop-blur-sm" />

      {/* Form container - fills space with flex on mobile */}
      <div className="relative z-10 flex h-full w-full max-w-md flex-col justify-between gap-8 lg:h-auto lg:justify-center lg:gap-0">
        {/* Login Mode Toggle - PROMINENT AT TOP */}
        <div className="flex gap-2 justify-center mb-4">
          <button
            type="button"
            onClick={() => setLoginMode('backend')}
            className={`px-6 py-2.5 rounded-lg text-sm font-bold transition-all shadow-md ${
              loginMode === 'backend'
                ? 'bg-gold-500 text-navy-900 shadow-lg scale-105'
                : 'bg-slate-300 text-slate-700 hover:bg-slate-400'
            }`}
            disabled={isLoading}
          >
            Direct Login
          </button>
          <button
            type="button"
            onClick={() => setLoginMode('supabase')}
            className={`px-6 py-2.5 rounded-lg text-sm font-bold transition-all shadow-md ${
              loginMode === 'supabase'
                ? 'bg-gold-500 text-navy-900 shadow-lg scale-105'
                : 'bg-slate-300 text-slate-700 hover:bg-slate-400'
            }`}
            disabled={isLoading}
          >
            Supabase Login
          </button>
        </div>
        
        {loginMode === 'backend' && (
          <div className="text-center text-xs text-green-600 font-semibold mb-2 bg-green-50 p-2 rounded">
            Enter your backend credentials below
          </div>
        )}
        {loginMode === 'supabase' && (
          <div className="text-center text-xs text-blue-600 font-semibold mb-2 bg-blue-50 p-2 rounded">
            Sign in with your Supabase account
          </div>
        )}
      
      {/* Header with Logos */}
        <div className="mb-4 text-center lg:mb-6">
          {/* Company Logos - Equal dimensions, bounded within container */}
          <div className="mb-6 flex w-full max-w-full items-center justify-center gap-2 sm:mb-8 sm:gap-4">
            {/* Vaibhav Vyapaar Logo */}
            <div className="flex h-10 w-[38%] max-w-[11rem] flex-shrink items-center justify-center sm:h-14 sm:w-44">
              <img 
                src="/logos/vaibhav-vyapaar.png" 
                alt="Vaibhav Vyapaar" 
                className="h-full w-full object-contain"
                loading="eager"
              />
            </div>

            {/* Light Blue Separator Line */}
            <div className="h-10 w-0.5 flex-shrink-0 bg-gradient-to-b from-transparent via-blue-400 to-transparent sm:h-12" />

            {/* LoanFront Logo */}
            <div className="flex h-10 w-[38%] max-w-[11rem] flex-shrink items-center justify-center sm:h-14 sm:w-44">
              <img 
                src="/logos/loanfront.png" 
                alt="LoanFront" 
                className="h-full w-full object-contain"
                loading="eager"
              />
            </div>
          </div>

          {/* Branding */}
          <h1 className="text-2xl lg:text-3xl font-bold text-navy-900 font-display tracking-tight">
            Vaibhav Vyapaar
          </h1>
          <p className="text-sm font-semibold text-gold-500 mt-1 uppercase tracking-widest">
            HR Portal
          </p>
          <p className="text-xs text-slate-500 mt-2 mb-4 lg:mb-6 font-medium">
          </p>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="space-y-10 lg:space-y-4">
          {/* Email/Username Field */}
          <div>
            <label htmlFor="username" className="block text-sm font-semibold text-navy-900 mb-2">
              Email or Username
            </label>
            <div className="relative group">
              <Mail className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 text-slate-400 group-focus-within:text-gold-500 transition-colors" />
              <input
                id="username"
                type="text"
                name="username"
                value={formData.username}
                onChange={handleChange}
                placeholder="Enter your email or username"
                disabled={isLoading}
                className={`w-full pl-12 pr-4 py-3 rounded-xl border-2 transition-all duration-200 focus:outline-none ${
                  errors.username
                    ? 'border-red-400 bg-red-50/50 focus:border-red-500 focus:shadow-lg focus:shadow-red-500/10'
                    : 'border-slate-200 bg-white/80 focus:border-gold-500 focus:shadow-lg focus:shadow-gold-500/20'
                } disabled:opacity-50 disabled:cursor-not-allowed placeholder:text-slate-400 font-medium`}
              />
            </div>
            {errors.username && (
              <p className="mt-2 text-sm text-red-600 font-medium flex items-center gap-1">
                <span className="text-red-500">●</span>
                {errors.username}
              </p>
            )}
          </div>

          {/* Password Field */}
          <div>
            <label htmlFor="password" className="block text-sm font-semibold text-navy-900 mb-2">
              Password
            </label>
            <div className="relative group">
              <Lock className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 text-slate-400 group-focus-within:text-gold-500 transition-colors" />
              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                name="password"
                value={formData.password}
                onChange={handleChange}
                placeholder="••••••••"
                disabled={isLoading}
                className={`w-full pl-12 pr-12 py-3 rounded-xl border-2 transition-all duration-200 focus:outline-none ${
                  errors.password
                    ? 'border-red-400 bg-red-50/50 focus:border-red-500 focus:shadow-lg focus:shadow-red-500/10'
                    : 'border-slate-200 bg-white/80 focus:border-gold-500 focus:shadow-lg focus:shadow-gold-500/20'
                } disabled:opacity-50 disabled:cursor-not-allowed placeholder:text-slate-400 font-medium`}
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                disabled={isLoading}
                className="absolute right-4 top-1/2 -translate-y-1/2 text-slate-400 hover:text-gold-500 transition-colors disabled:cursor-not-allowed"
              >
                {showPassword ? (
                  <EyeOff className="h-5 w-5" />
                ) : (
                  <Eye className="h-5 w-5" />
                )}
              </button>
            </div>
            {errors.password && (
              <p className="mt-2 text-sm text-red-600 font-medium flex items-center gap-1">
                <span className="text-red-500">●</span>
                {errors.password}
              </p>
            )}
          </div>

          {/* Remember Me */}
          <label className="flex items-center gap-3 cursor-pointer group">
            <input
              type="checkbox"
              name="rememberMe"
              checked={formData.rememberMe}
              onChange={handleChange}
              disabled={isLoading}
              className="w-5 h-5 rounded-lg border-2 border-slate-300 accent-gold-500 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed transition-all group-hover:border-gold-500"
            />
            <span className="text-sm text-slate-700 font-medium group-hover:text-gold-600 transition-colors">
              Remember me for 30 days
            </span>
          </label>

          {/* Form-level error (network / server errors) */}
          {errors.form && (
            <div className="p-3 rounded-xl border border-red-300 bg-red-50 text-sm text-red-700 font-medium flex items-center gap-2">
              <span className="text-red-500">●</span>
              <span>{errors.form}</span>
            </div>
          )}

          {/* Sign In Button */}
          <button
            type="submit"
            disabled={isLoading}
            className="w-full bg-gradient-to-r from-gold-400 to-gold-500 hover:from-gold-500 hover:to-gold-600 disabled:from-slate-300 disabled:to-slate-300 text-navy-900 font-bold py-3 rounded-xl transition-all duration-200 shadow-lg hover:shadow-xl hover:-translate-y-0.5 disabled:shadow-none disabled:cursor-not-allowed disabled:-translate-y-0 flex items-center justify-center gap-2 mt-6"
          >
            {isLoading ? (
              <>
                <Loader className="h-5 w-5 animate-spin" />
                <span>Signing in...</span>
              </>
            ) : (
              <>
                <span>🔓</span>
                <span>Sign In</span>
              </>
            )}
          </button>

          {/* Forgot Password */}
          <div className="text-center mt-4 hidden lg:block">
            <button
              type="button"
              className="text-sm text-gold-500 hover:text-gold-600 font-semibold hover:underline transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              disabled={isLoading}
            >
              Forgot your password?
            </button>
          </div>
        </form>

        {/* Footer */}
        <div className="mt-10 lg:mt-8 pt-10 lg:pt-6 border-t border-slate-200/50 text-center text-xs text-slate-500 font-medium">
          <p>© 2026 VAIBHAV VYAPAAR | All Rights Reserved.</p>
        </div>
      </div>
    </div>
  );
}

export default LoginForm;
