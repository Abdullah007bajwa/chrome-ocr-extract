import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Any
import fitz  # PyMuPDF

logger = logging.getLogger("chrome_ocr_extract.extractor")


def get_page_structure_with_pymupdf(pdf_path: Path) -> List[Dict[str, Any]]:
    """
    Get page structure from PDF using PyMuPDF.
    
    Args:
        pdf_path: Path to PDF file
        
    Returns:
        List of page dicts with page_num, text_length, and text_sample
    """
    logger.info(f"Analyzing PDF structure for {pdf_path.name} using PyMuPDF...")
    try:
        doc = fitz.open(pdf_path)
        page_structure = []
        for i, page in enumerate(doc):
            text = page.get_text()
            page_structure.append({
                'page_num': i + 1,
                'text_length': len(text),
                'text_sample': text[:200]
            })
        logger.info(f"Successfully extracted structure for {len(page_structure)} pages")
        return page_structure
    except Exception as e:
        logger.error(f"Failed to analyze PDF structure: {e}")
        raise


def split_text_by_pages(
    full_text: str,
    page_structure: List[Dict[str, Any]],
    total_pages: int
) -> List[Dict[str, Any]]:
    """
    Split full Chrome OCR text into pages using PyMuPDF page structure.
    
    Args:
        full_text: Full text from Chrome OCR
        page_structure: Page structure from PyMuPDF
        total_pages: Total number of pages
        
    Returns:
        List of page dicts with page_num and text
    """
    logger.info(f"Splitting {len(full_text)} characters into {total_pages} pages...")
    
    if not page_structure or total_pages == 0:
        logger.warning("No page structure available, splitting evenly")
        pages = []
        chars_per_page = len(full_text) // total_pages if total_pages > 0 else len(full_text)
        for i in range(total_pages):
            start = i * chars_per_page
            end = (i + 1) * chars_per_page if i < total_pages - 1 else len(full_text)
            pages.append({
                'page_num': i + 1,
                'text': full_text[start:end]
            })
        return pages
    
    # Calculate approximate text length per page from PyMuPDF
    total_pymupdf_chars = sum(p.get('text_length', 0) for p in page_structure)
    
    if total_pymupdf_chars == 0:
        logger.warning("PyMuPDF extracted no text, splitting Chrome OCR text evenly")
        pages = []
        chars_per_page = len(full_text) // total_pages if total_pages > 0 else len(full_text)
        for i in range(total_pages):
            start = i * chars_per_page
            end = (i + 1) * chars_per_page if i < total_pages - 1 else len(full_text)
            pages.append({
                'page_num': i + 1,
                'text': full_text[start:end]
            })
        return pages
    
    # Split proportionally based on PyMuPDF page lengths
    pages = []
    chrome_text_pos = 0
    
    for page_info in page_structure:
        page_num = page_info.get('page_num', 0)
        pymupdf_length = page_info.get('text_length', 0)
        
        # Calculate proportion of this page
        proportion = pymupdf_length / total_pymupdf_chars
        
        # Calculate how many chars from Chrome OCR text belong to this page
        page_chars = int(len(full_text) * proportion)
        
        # Extract text for this page
        page_text = full_text[chrome_text_pos:chrome_text_pos + page_chars]
        chrome_text_pos += page_chars
        
        pages.append({
            'page_num': page_num,
            'text': page_text
        })
    
    # Handle remaining text due to rounding
    if chrome_text_pos < len(full_text):
        remaining = full_text[chrome_text_pos:]
        if pages:
            pages[-1]['text'] += remaining
        else:
            pages.append({
                'page_num': 1,
                'text': remaining
            })
            
    return pages


def extract_chapter_text(
    pages: List[Dict[str, Any]],
    chapter_info: Dict[str, Any]
) -> str:
    """
    Extract text for a specific chapter from page-wise text.
    
    Args:
        pages: List of page dicts with page_num and text
        chapter_info: Chapter info containing start_page and end_page
        
    Returns:
        Chapter text
    """
    start_page = chapter_info.get('start_page', 1)
    end_page = chapter_info.get('end_page', start_page)
    
    chapter_pages = [
        p for p in pages
        if start_page <= p.get('page_num', 0) <= end_page
    ]
    
    if not chapter_pages:
        return ""
    
    return '\n\n'.join(p.get('text', '') for p in chapter_pages)


def load_toc_info(toc_path: Path) -> Dict[str, Any]:
    """Load TOC JSON schema."""
    with open(toc_path, 'r', encoding='utf-8') as f:
        return json.load(f)
