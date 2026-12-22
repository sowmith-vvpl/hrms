import { useState, useEffect } from 'react';

// Team data in exact order with animation files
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

// Simple global cache
const animationCache = {};

/**
 * SIMPLIFIED animation preloader
 * Ultra-fast loading with instant display
 */
export function useAnimationPreloader() {
  const [isPreloaded, setIsPreloaded] = useState(false);

  useEffect(() => {
    // Mark as ready immediately (don't block anything)
    setIsPreloaded(true);

    // Load animations in background (very low priority)
    setTimeout(() => {
      loadAllAnimationsInBackground();
    }, 3000); // Wait 3 seconds after page load, then start loading
  }, []);

  return {
    isPreloaded,
  };
}

// Load all animations in background (non-blocking)
const loadAllAnimationsInBackground = async () => {
  for (const team of TEAM_SEQUENCE) {
    try {
      const res = await fetch(`/animations/${team.file}`);
      if (res.ok) {
        const data = await res.json();
        animationCache[team.file] = data;
        console.log(`[Preload] Cached: ${team.file}`);
      }
    } catch (err) {
      console.warn(`[Preload] Failed: ${team.file}`);
    }
  }
};

// Export for use in components
export const getPreloadedAnimation = (fileName) => {
  return animationCache[fileName] || null;
};

// Load single animation (prioritized)
export const loadAnimationAsync = async (fileName) => {
  // Return from cache if available
  if (animationCache[fileName]) {
    return animationCache[fileName];
  }

  // Fetch it
  try {
    const res = await fetch(`/animations/${fileName}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    animationCache[fileName] = data;
    console.log(`[Load] Fetched: ${fileName}`);
    return data;
  } catch (err) {
    console.error(`[Load] Error: ${fileName}`, err);
    return null;
  }
};

// Export team sequence
export const getTeamDuration = (index) => {
  return (TEAM_SEQUENCE[index]?.duration || 5) * 1000;
};
