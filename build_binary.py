import os
import sys
import shutil
import subprocess
from pathlib import Path

def build():
    print("=== chrome-ocr-extract Binary Builder ===")
    
    project_dir = Path(__file__).parent.resolve()
    build_browsers_dir = project_dir / "build_browsers"
    
    # 1. Clean previous build files
    print("\nCleaning previous build artifacts...")
    for folder in ['build', 'dist', 'build_browsers']:
        path = project_dir / folder
        if path.exists():
            shutil.rmtree(path)
            print(f"Removed {folder}/")
            
    # 2. Install Playwright Chromium locally
    print("\nInstalling Playwright Chromium locally in project directory...")
    # Set temporary environment variable so Playwright downloads here
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(build_browsers_dir)
    try:
        subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
        print("Playwright Chromium installed successfully.")
    except Exception as e:
        print(f"Error installing Playwright Chromium: {e}", file=sys.stderr)
        sys.exit(1)
        
    # 3. Verify the browser directory is not empty
    if not build_browsers_dir.exists() or not list(build_browsers_dir.glob("**/*")):
        print("Error: build_browsers directory is empty or does not exist.", file=sys.stderr)
        sys.exit(1)
        
    # 4. Construct PyInstaller command
    # Separator is ; on Windows, : on Linux/macOS
    sep = ";" if os.name == "nt" else ":"
    
    # Find entry script
    entry_script = project_dir / "src" / "chrome_ocr_extract" / "cli.py"
    
    cmd = [
        sys.executable,
        "-m", "PyInstaller",
        "--onefile",
        "--name", "chrome-ocr-extract",
        "--add-data", f"build_browsers{sep}ms-playwright",
        str(entry_script)
    ]
    
    print(f"\nRunning PyInstaller command:\n{' '.join(cmd)}")
    
    try:
        subprocess.run(cmd, check=True)
        print("\n=== Build Completed Successfully! ===")
        print(f"Executable is located in: {project_dir / 'dist' / 'chrome-ocr-extract'}")
    except FileNotFoundError:
        print("Error: PyInstaller command not found. Please install it first: pip install pyinstaller", file=sys.stderr)
        sys.exit(1)
    except subprocess.CalledProcessError as e:
        print(f"Error running PyInstaller: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    build()
