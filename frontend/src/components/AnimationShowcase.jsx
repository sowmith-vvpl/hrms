import React, { useEffect } from 'react';
import { useAnimationSequence } from '../hooks/useAnimationSequence';
import { useAnimationPreloader } from '../hooks/useAnimationPreloader';
import { loadAnimationAsync } from '../hooks/useAnimationPreloader';
import LottiePlayer from './LottiePlayer';

/**
 * Animation Showcase - Ultra Simple
 * Just display current animation, that's it
 */

const TEAM_ANIMATIONS = [
  { id: 0, name: 'Tech', fileName: 'Software engineer.json' },
  { id: 1, name: 'Data & Risk', fileName: 'Site Analytics Dashboard _ Site Stats Concept Illustration _ Business Analytics.json' },
  { id: 2, name: 'Onboarding', fileName: 'Onboarding.json' },
  { id: 3, name: 'vKYC', fileName: 'KYC Verification.json' },
  { id: 4, name: 'Under Writing', fileName: 'UnderWriting.json' },
  { id: 5, name: 'Tele-Sales', fileName: 'Loan.json' },
  { id: 6, name: 'Finance', fileName: 'Finance Balancing.json' },
  { id: 7, name: 'Collections', fileName: 'collections.json' },
  { id: 8, name: 'Customer Support Voice', fileName: 'Customer support.json' },
  { id: 9, name: 'Email Support', fileName: 'email.json' },
  { id: 10, name: 'App_Rating', fileName: 'App_rating.json' },
  { id: 11, name: 'Quality & Training', fileName: 'Quality and training.json' },
];

export function AnimationShowcase() {
  const { currentTeam, currentTeamIndex, isTransitioning, totalTeams, TEAM_SEQUENCE, onAnimationReady } = useAnimationSequence();
  const { isPreloaded } = useAnimationPreloader();

  const currentAnimation = TEAM_ANIMATIONS[currentTeamIndex];
  const fileName = currentAnimation?.fileName;

  // Preload next animation in background
  useEffect(() => {
    if (!isPreloaded) return;
    const nextIndex = (currentTeamIndex + 1) % TEAM_ANIMATIONS.length;
    const nextFile = TEAM_ANIMATIONS[nextIndex]?.fileName;
    if (nextFile) {
      loadAnimationAsync(nextFile).catch(() => {}); // Silent fail
    }
  }, [currentTeamIndex, isPreloaded]);

  return (
    <div className="hidden lg:flex lg:w-1/2 flex-col items-center justify-center p-12 relative overflow-hidden">
      {/* Background */}
      <div className="absolute inset-0 bg-gradient-to-br from-blue-500/5 via-purple-500/5 to-pink-500/5" />
      <div className="absolute top-20 left-10 w-72 h-72 bg-blue-300/5 rounded-full mix-blend-multiply filter blur-3xl animate-pulse" />
      <div className="absolute bottom-20 right-10 w-72 h-72 bg-purple-300/5 rounded-full mix-blend-multiply filter blur-3xl animate-pulse" />

      {/* Content */}
      <div className="relative z-10 flex flex-col items-center">
        {/* Animation Box */}
        <div className={`relative transition-opacity duration-500 ${isTransitioning ? 'opacity-0 scale-95' : 'opacity-100 scale-100'}`}>
          <div className="relative bg-white/80 backdrop-blur-xl rounded-3xl shadow-2xl p-5 border border-white/20 w-[320px] h-[320px] flex items-center justify-center">
            {fileName && (
              <LottiePlayer
                key={currentTeamIndex}
                fileName={fileName}
                loop={true}
                autoplay={true}
                containerClassName="w-[280px] h-[280px]"
                onLoadComplete={onAnimationReady}
                onError={(error) => {
                  console.error('[AnimationShowcase] Animation failed:', error.message);
                }}
              />
            )}
          </div>
        </div>

        {/* Team Name */}
        <div className={`mt-8 text-center transition-all duration-500 ${isTransitioning ? 'opacity-0 translate-y-2' : 'opacity-100 translate-y-0'}`}>
          <h3 className="text-2xl font-bold text-navy-900 font-display tracking-tight">
            {currentTeam?.name}
          </h3>
          <p className="text-sm text-slate-500 mt-2 font-medium">
            Team {currentTeamIndex + 1} of {totalTeams}
          </p>
        </div>

        {/* Progress Dots */}
        <div className="mt-6 flex gap-2">
          {TEAM_SEQUENCE?.map((_, index) => (
            <div
              key={index}
              className={`h-2 rounded-full transition-all duration-300 ${
                index === currentTeamIndex
                  ? 'w-8 bg-gold-500 shadow-lg shadow-gold-500/50'
                  : 'w-2 bg-slate-300'
              }`}
            />
          ))}
        </div>

        {/* Footer */}
        <p className="text-xs text-slate-400 mt-6 font-medium uppercase tracking-widest">
          Showcasing Our Teams
        </p>
      </div>
    </div>
  );
}

export default AnimationShowcase;
