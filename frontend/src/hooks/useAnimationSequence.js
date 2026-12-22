import { useState, useEffect, useCallback } from 'react';
import { getTeamDuration } from './useAnimationPreloader';

// Team data in exact order with animation files and their durations (in seconds)
const TEAM_SEQUENCE = [
  { id: 1, name: 'Tech Team', file: 'Software engineer.json', duration: 5.01 },
  { id: 2, name: 'Data & Risk Team', file: 'Site Analytics Dashboard _ Site Stats Concept Illustration _ Business Analytics.json', duration: 4.06 },
  { id: 3, name: 'Onboarding Team', file: 'Onboarding.json', duration: 3.03 },
  { id: 4, name: 'vKYC Team', file: 'KYC Verification.json', duration: 4.0 },
  { id: 5, name: 'Under Writing Team', file: 'UnderWriting.json', duration: 6.5 },
  { id: 6, name: 'Tele-Sales Team', file: 'Loan.json', duration: 3.0 },
  { id: 7, name: 'Finance Team', file: 'Finance Balancing.json', duration: 6.0 },
  { id: 8, name: 'Collections Team', file: 'collections.json', duration: 5.07 },
  { id: 9, name: 'Customer Support Voice Team', file: 'Customer support.json', duration: 6.0 },
  { id: 10, name: 'Email Support Team', file: 'email.json', duration: 8.0 },
  { id: 11, name: 'App Rating Team', file: 'App_rating.json', duration: 2.9 },
  { id: 12, name: 'Quality & Training Team', file: 'Quality and training.json', duration: 6.0 },
];

export const useAnimationSequence = () => {
  const [currentTeamIndex, setCurrentTeamIndex] = useState(0);
  const [isTransitioning, setIsTransitioning] = useState(false);
  const [isAnimationReady, setIsAnimationReady] = useState(false);

  const currentTeam = TEAM_SEQUENCE[currentTeamIndex];
  const currentDuration = getTeamDuration(currentTeamIndex); // Duration in milliseconds

  // Called by LottiePlayer when animation finishes loading
  const onAnimationReady = useCallback(() => {
    setIsAnimationReady(true);
  }, []);

  const goToNextTeam = useCallback(() => {
    setIsTransitioning(true);
    setIsAnimationReady(false); // Reset for next animation

    setTimeout(() => {
      setCurrentTeamIndex((prev) => (prev + 1) % TEAM_SEQUENCE.length);
      setIsTransitioning(false);
    }, 500); // Fade out duration
  }, []);

  // Auto-advance to next team, but only after animation is ready and displayed
  useEffect(() => {
    // Don't start timer until animation is ready
    if (!isAnimationReady) {
      return;
    }

    // Use the actual duration of the current animation + 500ms fade transition
    const totalDuration = currentDuration + 500;

    const timer = setTimeout(
      () => {
        goToNextTeam();
      },
      totalDuration
    );

    return () => clearTimeout(timer);
  }, [currentTeamIndex, isAnimationReady, currentDuration, goToNextTeam]);

  return {
    currentTeam,
    currentTeamIndex,
    isTransitioning,
    totalTeams: TEAM_SEQUENCE.length,
    TEAM_SEQUENCE,
    onAnimationReady,
    currentDuration,
  };
};
