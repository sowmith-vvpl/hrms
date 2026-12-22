import React, { Suspense, lazy, useState } from 'react';
import LoginForm from '../components/LoginForm';

const Galaxy = lazy(() => import('../components/Galaxy'));
const AnimationShowcase = lazy(() => import('../components/AnimationShowcase'));

export function Login({ onLoginSuccess }) {
  const [isLoading, setIsLoading] = useState(false);

  const handleLoginSuccess = (authResult) => {
    setIsLoading(true);
    onLoginSuccess(authResult);
  };

  return (
    <div className="w-full min-h-dvh lg:min-h-screen lg:flex lg:flex-row flex flex-col bg-gradient-to-br from-slate-50 via-white to-slate-50 overflow-hidden relative">
      {/* Galaxy Background - Desktop/Tablet only */}
      <div className="hidden lg:block absolute inset-0 z-0">
        <Suspense fallback={null}>
          <Galaxy
            density={0.8}
            glowIntensity={0.4}
            flareIntensity={1}
            starSpeed={0.3}
            mouseRepulsion={true}
            clickWarp={true}
            opacity={0.15}
            starColors={['#3B82F6', '#60A5FA', '#93C5FD']}
            backgroundColor="#ffffff"
            layers={5}
            intro={true}
          />
        </Suspense>
      </div>

      {/* Animated background elements */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none z-0">
        {/* Gradient orbs */}
        <div className="absolute top-0 left-1/4 w-96 h-96 bg-gold-200/10 rounded-full mix-blend-multiply filter blur-3xl animate-blob" />
        <div className="absolute top-0 right-1/4 w-96 h-96 bg-blue-200/10 rounded-full mix-blend-multiply filter blur-3xl animate-blob animation-delay-2000" />
        <div className="absolute bottom-0 left-1/2 w-96 h-96 bg-purple-200/10 rounded-full mix-blend-multiply filter blur-3xl animate-blob animation-delay-4000" />
      </div>

      {/* Mobile header - minimalist */}
      <div className="lg:hidden w-full bg-white/10 backdrop-blur-xl border-b border-slate-200/20 px-4 py-3 relative z-10">
      </div>

      {/* Animation Showcase (Left Panel) */}
      <Suspense fallback={<div className="hidden lg:block lg:w-1/2" />}>
        <AnimationShowcase />
      </Suspense>

      {/* Login Form (Right Panel) */}
      <LoginForm onLoginSuccess={handleLoginSuccess} />

      {/* Loading overlay */}
      {isLoading && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm flex items-center justify-center">
          <div className="bg-white rounded-2xl p-8 shadow-2xl">
            <div className="flex flex-col items-center gap-4">
              <div className="w-16 h-16 border-4 border-slate-200 border-t-gold-500 rounded-full animate-spin" />
              <p className="text-sm font-semibold text-slate-600">Redirecting...</p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default Login;
