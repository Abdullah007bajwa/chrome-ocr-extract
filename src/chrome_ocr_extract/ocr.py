import logging
import os
import re
import time
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from urllib.parse import urlparse

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

try:
    import pyperclip
    PYPERCLIP_AVAILABLE = True
except ImportError:
    PYPERCLIP_AVAILABLE = False

logger = logging.getLogger("chrome_ocr_extract.ocr")


def clean_url(url: str) -> str:
    """Clean URL by removing double slashes and normalizing."""
    if not url:
        return url
    if url.startswith('http://'):
        scheme = 'http://'
        rest = url[7:]
    elif url.startswith('https://'):
        scheme = 'https://'
        rest = url[8:]
    else:
        scheme = ''
        rest = url
    rest = re.sub(r'//+', '/', rest)
    cleaned = scheme + rest
    parsed = urlparse(cleaned)
    if parsed.scheme:
        cleaned = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        if parsed.query:
            cleaned += f"?{parsed.query}"
        if parsed.fragment:
            cleaned += f"#{parsed.fragment}"
    else:
        cleaned = re.sub(r'/+', '/', cleaned)
    return cleaned


def clean_ocr_text(text: str, watermark_patterns: Optional[List[str]] = None) -> str:
    """
    Clean extracted text by normalizing whitespace, line breaks, and optionally
    removing custom watermarks. No language-specific leakage.
    """
    if not text:
        return ""

    # Normalize line breaks
    text = re.sub(r'\r\n', '\n', text)
    text = re.sub(r'\r', '\n', text)

    # Normalize horizontal whitespace
    text = re.sub(r'[ \t]+', ' ', text)

    lines = text.split('\n')
    cleaned_lines = []

    for line in lines:
        cleaned_line = line.strip()
        
        # Apply user-defined watermark removals if provided
        if watermark_patterns:
            for pattern in watermark_patterns:
                cleaned_line = re.sub(pattern, '', cleaned_line)
                
        cleaned_line = cleaned_line.strip()
        if cleaned_line:
            cleaned_lines.append(cleaned_line)

    cleaned_text = '\n'.join(cleaned_lines)
    # Normalize multiple newlines (3+ consecutive -> 2)
    cleaned_text = re.sub(r'\n{3,}', '\n\n', cleaned_text)
    return cleaned_text.strip()


def verify_pdf_content_in_dom(page, max_wait_time: int = 60, check_interval: int = 5) -> bool:
    """Verify that PDF content is rendered in Chrome's PDF viewer shadow DOM."""
    logger.info("Verifying PDF content is rendered in DOM...")
    waited = 0
    while waited < max_wait_time:
        try:
            has_content = page.evaluate("""
                () => {
                    const viewer = document.querySelector('pdf-viewer');
                    if (viewer && viewer.shadowRoot) {
                        const pages = viewer.shadowRoot.querySelectorAll('[class*="page"], [id*="page"]');
                        if (pages && pages.length > 0) {
                            const firstPage = pages[0];
                            const hasText = firstPage.innerText && firstPage.innerText.trim().length > 0;
                            const hasImages = firstPage.querySelectorAll('img, canvas').length > 0;
                            const hasSpans = firstPage.querySelectorAll('span').length > 0;
                            return hasText || hasImages || hasSpans;
                        }
                        const embed = viewer.shadowRoot.querySelector('embed[type="application/pdf"]');
                        if (embed) {
                            return true;
                        }
                    }
                    return false;
                }
            """)
            if has_content:
                logger.info(f"PDF content is rendered in DOM after {waited}s - ready for OCR")
                return True
            time.sleep(check_interval)
            waited += check_interval
        except Exception as e:
            logger.debug(f"Error checking PDF DOM content: {e}")
            time.sleep(check_interval)
            waited += check_interval
    logger.warning("PDF content not verified in DOM, continuing anyway")
    return False


def _ensure_pdf_focus(page):
    """Ensure the PDF viewer window is focused before sending keyboard events."""
    try:
        page.bring_to_front()
        time.sleep(0.2)
        try:
            page.click('body', timeout=2000)
        except:
            try:
                page.click('pdf-viewer', timeout=2000)
            except:
                page.mouse.click(960, 540)
        time.sleep(0.3)
    except Exception as e:
        logger.debug(f"Failed to focus PDF (non-critical): {e}")


def extract_pdf_with_chrome_ocr(
    pdf_path_or_url: str,
    profile_dir: Optional[Path] = None,
    check_interval: float = 4.0,
    stable_checks: int = 2,
    stable_interval: float = 60.0,
    min_wait: float = 60.0,
    max_wait_seconds: float = 600.0,
    verbose: bool = True
) -> str:
    """
    Extract text from a PDF file using Chrome's built-in ScreenAI OCR.
    
    Args:
        pdf_path_or_url: Path to local PDF file or URL.
        profile_dir: Path to a directory for Chrome's user profile. If None, a temporary directory is used.
        check_interval: Seconds between Ctrl+A check polls (default: 4.0).
        stable_checks: Number of consecutive checks where text length must remain stable (default: 2).
        stable_interval: Minimum seconds between stability evaluations (default: 60.0).
        min_wait: Minimum seconds to wait after text is first detected before evaluating stability (default: 60.0).
        max_wait_seconds: Maximum total seconds to wait for OCR completion (default: 600.0).
        verbose: Enable verbose logging.
        
    Returns:
        Extracted raw text from PDF.
    """
    if not PLAYWRIGHT_AVAILABLE:
        raise ImportError("Playwright is not installed. Install with: pip install playwright && playwright install chromium")
    if not PYPERCLIP_AVAILABLE:
        raise ImportError("pyperclip is not installed. Install with: pip install pyperclip")

    # Handle local vs remote input
    pdf_path = Path(pdf_path_or_url)
    if pdf_path.exists() and pdf_path.is_file():
        absolute_path = pdf_path.resolve()
        posix_path = absolute_path.as_posix()
        if posix_path.startswith('/'):
            pdf_url = f"file://{posix_path}"
        else:
            normalized_path = posix_path.replace('\\', '/')
            pdf_url = f"file:///{normalized_path}"
        logger.info(f"Using local file: {absolute_path}")
    else:
        pdf_url = clean_url(pdf_path_or_url)
        logger.info(f"Using remote URL: {pdf_url}")

    # Set up user profile directory
    if not profile_dir:
        import tempfile
        profile_path = Path(tempfile.gettempdir()) / "chrome_ocr_extract_profile"
    else:
        profile_path = Path(profile_dir)
    profile_path.mkdir(parents=True, exist_ok=True)
    user_data_path = str(profile_path)
    logger.info(f"Using Chrome automation profile: {user_data_path}")

    with sync_playwright() as p:
        chrome_args = [
            '--force-renderer-accessibility',
            '--enable-features=ScreenAI',
            '--disable-pdf-download',
            '--no-sandbox',
        ]
        logger.info(f"Launching Chrome with arguments: {chrome_args}")
        
        # Launch Chrome persistent context
        context = p.chromium.launch_persistent_context(
            user_data_dir=user_data_path,
            channel="chrome",
            headless=False,  # Visible browser required for Chrome OCR
            args=chrome_args,
            viewport={'width': 1920, 'height': 1080}
        )
        
        pages = context.pages
        page = pages[0] if pages else context.new_page()
        page.on("download", lambda download: download.cancel())

        logger.info(f"Navigating to PDF viewer: {pdf_url}")
        try:
            page.goto(pdf_url, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            logger.warning(f"Navigation warning (continuing): {e}")

        # Wait for page layout setup
        time.sleep(3)
        try:
            page.wait_for_load_state("load", timeout=30000)
        except:
            pass

        # Verify PDF in DOM
        verify_pdf_content_in_dom(page, max_wait_time=45, check_interval=5)

        # Scroll PDF to trigger OCR for all pages
        logger.info("Scrolling PDF pages to trigger OCR background processing...")
        try:
            page_count = page.evaluate(r"""
                () => {
                    const viewer = document.querySelector('pdf-viewer');
                    if (viewer && viewer.shadowRoot) {
                        try {
                            const toolbar = viewer.shadowRoot.querySelector('viewer-toolbar') ||
                                           viewer.shadowRoot.querySelector('[id*="toolbar"]');
                            if (toolbar) {
                                const txt = toolbar.innerText || toolbar.textContent || "";
                                const match = txt.match(/(\d+)\s*\/\s*(\d+)/);
                                if (match) return parseInt(match[2]);
                            }
                        } catch (e) {}
                    }
                    return null;
                }
            """)
            if page_count:
                logger.info(f"Detected page count: {page_count}. Scrolling...")
            
            for _ in range(3):
                page.keyboard.press("End")
                time.sleep(1)
                page.keyboard.press("Home")
                time.sleep(1)
        except Exception as e:
            logger.warning(f"Unable to scroll PDF: {e}")

        # Stability loop setup
        logger.info("Monitoring OCR text stability...")
        pyperclip.copy("")
        time.sleep(0.2)

        last_text_length = 0
        stable_count = 0
        last_stable_count_time = None
        
        start_time = time.time()
        last_poll_time = 0.0
        
        text_found = False
        text_was_found_early = False
        extracted_text = ""

        while True:
            current_time = time.time()
            elapsed_time = current_time - start_time
            if elapsed_time > max_wait_seconds:
                logger.warning(f"Reached max wait timeout of {max_wait_seconds}s. Extracting current content.")
                break

            # Poll text copy via clipboard
            if current_time - last_poll_time >= check_interval:
                last_poll_time = current_time
                _ensure_pdf_focus(page)
                
                # Command select all & copy
                page.keyboard.press("Control+a")
                time.sleep(0.5)
                page.keyboard.press("Control+c")
                time.sleep(0.5)
                
                clipboard_content = pyperclip.paste().strip()
                current_length = len(clipboard_content)
                
                if current_length > 100:
                    text_found = True
                    extracted_text = clipboard_content
                    
                    if not text_was_found_early:
                        text_was_found_early = True
                        logger.info(f"Initial text found: {current_length} characters. Waiting minimum {min_wait}s total before starting stability evaluation...")
                    
                    # We only check stability after min_wait seconds have elapsed
                    if elapsed_time >= min_wait:
                        # Stability checks are evaluated spaced by stable_interval
                        now = time.time()
                        can_evaluate_stability = (
                            last_stable_count_time is None
                            or (now - last_stable_count_time) >= (stable_interval - 1.0)
                        )
                        
                        if can_evaluate_stability:
                            last_stable_count_time = now
                            length_diff = abs(current_length - last_text_length)
                            length_tolerance = max(100, int(last_text_length * 0.01))
                            
                            if verbose:
                                logger.info(f"Stability check: current={current_length}, last={last_text_length}, diff={length_diff}, tolerance={length_tolerance}")
                            
                            if last_text_length > 0 and length_diff <= length_tolerance:
                                stable_count += 1
                                logger.info(f"Text length stable: check {stable_count}/{stable_checks} (stable at {current_length} chars, elapsed: {elapsed_time:.1f}s)")
                                
                                if stable_count >= stable_checks:
                                    logger.info(f"OCR Complete: text stabilized across {stable_checks} evaluations.")
                                    break
                            else:
                                if last_text_length > 0 and current_length > last_text_length:
                                    logger.info(f"Text length increased from {last_text_length} to {current_length} (+{length_diff} chars). Resetting stability.")
                                stable_count = 0
                                last_text_length = current_length
                else:
                    if verbose:
                        logger.info(f"Waiting for OCR to start (current clipboard length: {current_length}, elapsed: {elapsed_time:.1f}s)...")
            
            # Sleep briefly to avoid busy waiting
            time.sleep(0.5)
        
        # Cleanup and close context
        context.close()

        if not text_found or not extracted_text:
            raise RuntimeError("No text could be extracted from PDF using Chrome OCR.")

        return clean_ocr_text(extracted_text)
