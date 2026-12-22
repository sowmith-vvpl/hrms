/**
 * useOptimizedData Hook
 * 
 * Provides optimized data fetching with:
 * - Automatic caching
 * - Automatic retry
 * - Request deduplication
 * - Performance tracking
 * - Stale-while-revalidate pattern
 * 
 * Usage:
 * const { data, isLoading, error, refetch } = useOptimizedData(
 *   'employees',
 *   () => optimizedAPI.listEmployees()
 * );
 */

import { useState, useEffect, useCallback, useRef } from 'react';
import optimizedAPI from '../services/optimizedApi';

export function useOptimizedData(cacheKey, fetchFn, options = {}) {
  const {
    enabled = true,
    staleTime = 5 * 60 * 1000, // 5 min
    refetchInterval = null,
    onSuccess = null,
    onError = null,
  } = options;

  const [data, setData] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);
  const [isRefetching, setIsRefetching] = useState(false);

  const cacheTimeRef = useRef(null);
  const refetchTimerRef = useRef(null);
  const shouldStopRetryRef = useRef(false); // Stop retrying on 401

  /**
   * Check if data is still fresh
   */
  const isStale = useCallback(() => {
    if (!cacheTimeRef.current) return true;
    return Date.now() - cacheTimeRef.current > staleTime;
  }, [staleTime]);

  /**
   * Fetch data with timing
   */
  const fetchData = useCallback(
    async (isRefetch = false) => {
      if (!enabled) return;

      try {
        if (!isRefetch) {
          setIsLoading(true);
        } else {
          setIsRefetching(true);
        }

        setError(null);

        const startTime = performance.now();
        const result = await fetchFn();
        const duration = performance.now() - startTime;

        console.log(`[useOptimizedData] ${cacheKey}: ${duration.toFixed(0)}ms`);

        setData(result);
        cacheTimeRef.current = Date.now();
        shouldStopRetryRef.current = false; // Reset on success

        if (onSuccess) {
          onSuccess(result);
        }
      } catch (err) {
        const errorMsg = err.message || 'Failed to fetch data';
        setError(errorMsg);
        console.error(`[useOptimizedData] Error in ${cacheKey}:`, err);

        // Stop retrying on 401 (unauthorized/token expired)
        if (errorMsg.includes('401')) {
          shouldStopRetryRef.current = true;
          console.warn(`[useOptimizedData] 401 Unauthorized - stopping retries for ${cacheKey}`);
        }

        if (onError) {
          onError(err);
        }
      } finally {
        setIsLoading(false);
        setIsRefetching(false);
      }
    },
    [cacheKey, fetchFn, enabled, onSuccess, onError]
  );

  /**
   * Initial load effect
   */
  useEffect(() => {
    if (!enabled) {
      // Clear data and state when disabled
      setData(null);
      setError(null);
      setIsLoading(false);
      cacheTimeRef.current = null;
      shouldStopRetryRef.current = false;
      return;
    }

    // Check if data is already cached
    const cached = optimizedAPI.cache.get(cacheKey);
    if (cached) {
      setData(cached);
      cacheTimeRef.current = Date.now();
      console.log(`[useOptimizedData] Cache hit: ${cacheKey}`);
    } else {
      // Fetch fresh data
      fetchData(false);
    }

    // Setup refetch interval if needed (but not if we got a 401)
    if (refetchInterval && !shouldStopRetryRef.current) {
      refetchTimerRef.current = setInterval(() => {
        // Don't retry if we hit a 401
        if (shouldStopRetryRef.current) {
          clearInterval(refetchTimerRef.current);
          return;
        }
        
        if (isStale()) {
          fetchData(true);
        }
      }, refetchInterval);
    }

    // Cleanup
    return () => {
      if (refetchTimerRef.current) {
        clearInterval(refetchTimerRef.current);
      }
    };
  }, [cacheKey, enabled, fetchData, refetchInterval, isStale]);

  /**
   * Manual refetch
   */
  const refetch = useCallback(() => {
    return fetchData(true);
  }, [fetchData]);

  /**
   * Invalidate cache
   */
  const invalidate = useCallback(() => {
    optimizedAPI.invalidateCache(cacheKey);
    cacheTimeRef.current = null;
    setData(null);
  }, [cacheKey]);

  return {
    data,
    isLoading,
    isRefetching,
    error,
    refetch,
    invalidate,
    isStale: isStale(),
  };
}

/**
 * usePaginatedData Hook
 * 
 * Optimized for paginated endpoints
 * Lazy loads pages on demand
 * 
 * Usage:
 * const { items, page, hasMore, loadMore, isLoading } = usePaginatedData(
 *   () => optimizedAPI.listEmployees(page, 50)
 * );
 */
export function usePaginatedData(fetchFn, pageSize = 50) {
  const [items, setItems] = useState([]);
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(true);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  /**
   * Load next page
   */
  const loadMore = useCallback(async () => {
    setIsLoading(true);
    setError(null);

    try {
      const startTime = performance.now();
      const result = await fetchFn(page, pageSize);
      const duration = performance.now() - startTime;

      console.log(`[usePaginatedData] Page ${page}: ${duration.toFixed(0)}ms`);

      if (result.data && Array.isArray(result.data)) {
        setItems(prev => [...prev, ...result.data]);

        // Check if more pages available
        setHasMore((result.data?.length || 0) === pageSize);
        setPage(p => p + 1);
      }
    } catch (err) {
      setError(err.message || 'Failed to load more items');
      console.error('[usePaginatedData] Error:', err);
    } finally {
      setIsLoading(false);
    }
  }, [page, pageSize, fetchFn]);

  /**
   * Reset pagination
   */
  const reset = useCallback(() => {
    setItems([]);
    setPage(1);
    setHasMore(true);
    setError(null);
  }, []);

  return {
    items,
    page,
    hasMore,
    isLoading,
    error,
    loadMore,
    reset,
  };
}

/**
 * useOptimizedMutation Hook
 * 
 * For mutations (create, update, delete)
 * Invalidates related caches automatically
 * 
 * Usage:
 * const { mutate, isLoading } = useOptimizedMutation(
 *   (data) => optimizedAPI.createEmployee(data),
 *   ['org/employees', 'org/tree']  // caches to invalidate
 * );
 */
export function useOptimizedMutation(mutationFn, invalidateCaches = [], options = {}) {
  const { onSuccess = null, onError = null } = options;

  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  /**
   * Execute mutation
   */
  const mutate = useCallback(
    async (variables) => {
      setIsLoading(true);
      setError(null);

      try {
        const startTime = performance.now();
        const result = await mutationFn(variables);
        const duration = performance.now() - startTime;

        console.log(`[useOptimizedMutation] ${duration.toFixed(0)}ms`);

        // Invalidate related caches
        invalidateCaches.forEach(pattern => {
          optimizedAPI.invalidateCache(pattern);
        });

        if (onSuccess) {
          onSuccess(result);
        }

        return result;
      } catch (err) {
        const errorMsg = err.message || 'Mutation failed';
        setError(errorMsg);
        console.error('[useOptimizedMutation] Error:', err);

        if (onError) {
          onError(err);
        }

        throw err;
      } finally {
        setIsLoading(false);
      }
    },
    [mutationFn, invalidateCaches, onSuccess, onError]
  );

  return {
    mutate,
    isLoading,
    error,
  };
}

/**
 * Performance Profiling Hook
 * 
 * Tracks and logs performance metrics
 */
export function usePerformanceProfile(label) {
  useEffect(() => {
    const startTime = performance.now();

    return () => {
      const duration = performance.now() - startTime;
      console.log(`[Performance] ${label}: ${duration.toFixed(0)}ms`);
    };
  }, [label]);
}

/**
 * Cache Stats Hook
 * 
 * Get current cache statistics
 * Useful for debugging
 */
export function useCacheStats() {
  const [stats, setStats] = useState(null);

  useEffect(() => {
    const timer = setInterval(() => {
      setStats(optimizedAPI.getCacheStats());
    }, 1000);

    return () => clearInterval(timer);
  }, []);

  return stats;
}
