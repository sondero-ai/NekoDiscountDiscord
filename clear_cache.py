#!/usr/bin/env python3
"""
Script to clear the cache data for testing
"""
import os
from src.utils.logger import logger
from src.utils.excel_cache import ExcelCache

def main():
    """Clear all cache data"""
    logger.info("🧹 Cleaning cache data...")
    
    # Create cache instance
    cache = ExcelCache()
    
    # Clear all cache
    cache.clear_all()
    
    # Verify it's gone
    if os.path.exists(cache.cache_file):
        logger.error(f"❌ Failed to delete cache file: {cache.cache_file}")
    else:
        logger.info(f"✅ Successfully cleared cache file: {cache.cache_file}")

if __name__ == "__main__":
    main() 