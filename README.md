# chrome-ocr-extract

[![PyPI Version](https://img.shields.io/pypi/v/chrome-ocr-extract.svg)](https://pypi.org/project/chrome-ocr-extract/)
[![GitHub Repository](https://img.shields.io/badge/github-repo-blue.svg)](https://github.com/Abdullah007bajwa/chrome-ocr-extract)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/Abdullah007bajwa/chrome-ocr-extract/blob/main/LICENSE)

A generic command-line interface developed by **[NeuralNest](https://github.com/getneuralnest)** to extract high-quality text from scanned or image-based PDFs using Google Chrome's built-in ScreenAI OCR engine. 

Traditional PDF text extraction tools (like PyMuPDF or PyPDF2) struggle or produce garbled results when processing scanned documents. This tool automates a real Google Chrome instance running with accessibility and ScreenAI features enabled to capture high-accuracy OCR results at zero cost. It is highly suitable for complex scripts (such as Urdu, Arabic, etc.) as well as standard Latin scripts.

---

## Installation

### Method 1: Install via PyPI (Recommended)

You can install `chrome-ocr-extract` directly via pip:
```bash
pip install chrome-ocr-extract
```

Once installed, run the setup command to verify environment dependencies and download the browser binary cache:
```bash
chrome-ocr-extract setup
```

### Method 2: Install directly from GitHub

To install the latest development version directly from the repository without cloning:
```bash
pip install git+https://github.com/Abdullah007bajwa/chrome-ocr-extract.git
chrome-ocr-extract setup
```

### Method 3: Development / Installation from Source

1. Clone this repository and navigate to the project directory:
   ```bash
   git clone https://github.com/Abdullah007bajwa/chrome-ocr-extract.git
   cd chrome-ocr-extract
   ```

2. Create a virtual environment and install the package in editable mode:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate  # On Windows use: .venv\Scripts\activate
   pip install -e .
   ```

3. Run the setup subcommand:
   ```bash
   chrome-ocr-extract setup
   ```

### Method 4: Standalone Binary (No Python Required)

If you compiled or downloaded the standalone binary (`chrome-ocr-extract` or `chrome-ocr-extract.exe`):
1. Place the executable in a directory on your system's `PATH`.
2. Run the executable directly. The browser binaries are fully bundled inside the executable, so no secondary installation steps are needed.

---

## System Requirements

*   **Google Chrome**: Since the tool relies on Chrome's built-in ScreenAI engine, you must have the official Google Chrome browser installed on your host system.
*   **Linux Clipboard Tool**: On Linux systems, `pyperclip` requires a clipboard utility to read the copied text. Please install `xclip` or `xsel`:
    ```bash
    sudo apt-get install -y xclip
    ```

---

## Usage

### 1. Basic Text Extraction

Extract text from a single PDF:
```bash
chrome-ocr-extract extract /path/to/document.pdf -o ./output_dir
```

Extract text from all PDFs in a directory:
```bash
chrome-ocr-extract extract /path/to/pdf_directory -o ./output_dir
```

### 2. Custom Chapter Splitting via Table of Contents (TOC)

You can automatically split a PDF into separate chapter files by providing a Table-of-Contents JSON file with the `--toc` flag.

```bash
chrome-ocr-extract extract /path/to/urdu_textbook.pdf -o ./output_dir --toc ./urdu_toc.json --verbose
```

#### TOC JSON Schema
The `--toc` option expects a JSON file structured as follows. Specify the start page and end page (1-indexed, inclusive) for each chapter:

```json
{
  "chapters": {
    "1": {
      "title": "Introduction",
      "start_page": 5,
      "end_page": 12
    },
    "2": {
      "title": "Literature Review",
      "start_page": 13,
      "end_page": 28
    },
    "3": {
      "title": "Methodology",
      "start_page": 29,
      "end_page": 45
    }
  }
}
```

### 3. Configuring OCR Stability Parameters

The tool monitors OCR progress by copying text periodically and evaluating when the content length stabilizes. You can customize these thresholds:

*   `--check-interval <seconds>`: Frequency of clipboard polling (default: `4.0` seconds).
*   `--stable-checks <count>`: Number of consecutive stable checks required to finalize OCR (default: `2`).
*   `--stable-interval <seconds>`: Time interval between stability evaluations (default: `60.0` seconds).
*   `--min-wait <seconds>`: Minimum wait time before starting stability evaluations (default: `60.0` seconds).
*   `--max-wait <seconds>`: Maximum time limit before forcing completion (default: `600.0` seconds).

Example with aggressive timings for short PDFs:
```bash
chrome-ocr-extract extract document.pdf -o ./out --min-wait 15 --stable-interval 15 --verbose
```

---

## Development & Standalone Compilation

The compilation workflow is managed in the **[build_binary.py](build_binary.py)** script. To package a standalone binary:

1. Install PyInstaller in your python environment:
   ```bash
   pip install pyinstaller
   ```

2. Compile the binary:
   ```bash
   python build_binary.py
   ```

This script will download Chromium browser binaries into a local directory (`build_browsers/`), package the entire codebase, and produce a single distribution binary in `dist/chrome-ocr-extract` (approx. 150MB - 250MB).

---

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
