"""
Cache Service - In-memory caching with TTL for permissions
Prevents repeated database queries for the same data
"""

import time
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)


class CacheEntry:
    """Single cache entry with TTL"""
    def __init__(self, value: Any, ttl_seconds: int = 300):
        self.value = value
        self.created_at = time.time()
        self.ttl_seconds = ttl_seconds
    
    def is_expired(self) -> bool:
        """Check if cache entry has expired"""
        return time.time() - self.created_at > self.ttl_seconds
    
    def get(self) -> Optional[Any]:
        """Get value if not expired"""
        if self.is_expired():
            return None
        return self.value


class CacheService:
    """
    In-memory cache service for permissions and user data
    Reduces database queries significantly
    """
    
    _cache: Dict[str, CacheEntry] = {}
    _default_ttl = 300  # 5 minutes
    
    @classmethod
    def set(cls, key: str, value: Any, ttl_seconds: int = None) -> None:
        """
        Set cache entry
        
        Args:
            key: Cache key
            value: Value to cache
            ttl_seconds: Time to live in seconds (default: 5 min)
        """
        ttl = ttl_seconds or cls._default_ttl
        cls._cache[key] = CacheEntry(value, ttl)
        logger.debug(f"Cache SET: {key} (TTL: {ttl}s)")
    
    @classmethod
    def get(cls, key: str) -> Optional[Any]:
        """
        Get cached value
        
        Args:
            key: Cache key
        
        Returns:
            Cached value or None if not found/expired
        """
        if key not in cls._cache:
            logger.debug(f"Cache MISS: {key}")
            return None
        
        entry = cls._cache[key]
        value = entry.get()
        
        if value is None:
            del cls._cache[key]
            logger.debug(f"Cache EXPIRED: {key}")
            return None
        
        logger.debug(f"Cache HIT: {key}")
        return value
    
    @classmethod
    def delete(cls, key: str) -> None:
        """Delete cache entry"""
        if key in cls._cache:
            del cls._cache[key]
            logger.debug(f"Cache DELETE: {key}")
    
    @classmethod
    def clear_pattern(cls, pattern: str) -> None:
        """
        Clear all cache entries matching pattern
        
        Args:
            pattern: Pattern to match (e.g., "role:*" clears all role caches)
        """
        keys_to_delete = [
            key for key in cls._cache.keys()
            if pattern.replace("*", "") in key
        ]
        for key in keys_to_delete:
            del cls._cache[key]
        logger.info(f"Cache CLEAR PATTERN: {pattern} ({len(keys_to_delete)} entries)")
    
    @classmethod
    def cleanup_expired(cls) -> int:
        """
        Clean up expired entries
        
        Returns:
            Number of entries cleaned
        """
        expired_keys = [
            key for key, entry in cls._cache.items()
            if entry.is_expired()
        ]
        for key in expired_keys:
            del cls._cache[key]
        
        if expired_keys:
            logger.info(f"Cache cleanup: {len(expired_keys)} expired entries removed")
        
        return len(expired_keys)
    
    @classmethod
    def get_stats(cls) -> Dict[str, Any]:
        """Get cache statistics"""
        total_entries = len(cls._cache)
        expired_entries = sum(1 for entry in cls._cache.values() if entry.is_expired())
        
        return {
            "total_entries": total_entries,
            "expired_entries": expired_entries,
            "active_entries": total_entries - expired_entries
        }
