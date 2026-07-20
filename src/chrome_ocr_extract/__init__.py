"""
chrome-ocr-extract package.
"""

import os
import sys

__version__ = "0.1.0"

# If running inside a PyInstaller frozen executable, point Playwright to the bundled browser binaries.
if getattr(sys, 'frozen', False):
    bundle_dir = getattr(sys, '_MEIPASS', os.path.abspath(os.path.dirname(sys.executable)))
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.path.join(bundle_dir, "ms-playwright")
