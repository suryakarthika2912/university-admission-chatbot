import os
import sys

# Ensure src/ is on sys.path when invoked from the project root
base_dir = os.path.dirname(os.path.abspath(__file__))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from app import create_app  # noqa: E402

# Production WSGI application instance (debug disabled by default)
app = create_app()
