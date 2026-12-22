import React, { useEffect, useState, useRef } from 'react';
import { Lottie } from 'lottie-react';
import { loadAnimationAsync } from '../hooks/useAnimationPreloader';

/**
 * LottiePlayer Component - Using lottie-react v3.1.2 correctly
 * Uses named { Lottie } export, `src` prop, and `lottieRef` prop.
 */
export function LottiePlayer({
  fileName,
  loop = true,
  autoplay = true,
  containerClassName = 'w-[280px] h-[280px]',
  onLoadComplete,
  onError,
}) {
  const [animationData, setAnimationData] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [hasError, setHasError] = useState(false);
  const lottieRef = useRef(null);
  const onLoadCompleteRef = useRef(onLoadComplete);
  const onErrorRef = useRef(onError);

  onLoadCompleteRef.current = onLoadComplete;
  onErrorRef.current = onError;

  useEffect(() => {
    if (!fileName) {
      setIsLoading(false);
      return;
    }

    let isMounted = true;

    const loadAnimation = async () => {
      try {
        setIsLoading(true);
        setHasError(false);

        // Load animation
        const data = await loadAnimationAsync(fileName);

        if (!isMounted) return;

        if (data) {
          setAnimationData(data);
          setIsLoading(false);
          console.log(`[LottiePlayer] ✓ Loaded: ${fileName}`);
          onLoadCompleteRef.current?.();
        } else {
          throw new Error('Animation data is null');
        }
      } catch (error) {
        if (!isMounted) return;
        setHasError(true);
        setIsLoading(false);
        console.error(`[LottiePlayer] ✗ Error loading ${fileName}:`, error.message);
        onErrorRef.current?.(error);
      }
    };

    loadAnimation();

    return () => {
      isMounted = false;
    };
  }, [fileName]);

  return (
    <div 
      className={containerClassName} 
      style={{ 
        display: 'flex', 
        alignItems: 'center', 
        justifyContent: 'center',
        minHeight: '280px'
      }}
    >
      {isLoading && (
        <div className="text-center">
          <div className="text-6xl mb-2 animate-bounce">⏳</div>
          <p className="text-slate-500 font-medium text-sm">Loading...</p>
        </div>
      )}

      {hasError && (
        <div className="text-center">
          <div className="text-6xl mb-2">❌</div>
          <p className="text-red-500 font-medium text-sm">Failed to load</p>
        </div>
      )}

      {animationData && !isLoading && !hasError && (
        <Lottie
          lottieRef={lottieRef}
          src={animationData}
          loop={loop}
          autoplay={autoplay}
          rendererSettings={{
            preserveAspectRatio: 'xMidYMid meet',
          }}
          style={{ width: '100%', height: '100%' }}
        />
      )}
    </div>
  );
}

export default LottiePlayer;
