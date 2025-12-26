import os
import sys
import pytest

# Add the project root directory to Python path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

# Register pytest-asyncio plugin
pytest_plugins = ["pytest_asyncio"] 