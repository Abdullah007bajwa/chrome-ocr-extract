import logging
import os
import sys
import json
import subprocess
from pathlib import Path
from typing import Optional

import click

from chrome_ocr_extract.ocr import extract_pdf_with_chrome_ocr, PLAYWRIGHT_AVAILABLE, PYPERCLIP_AVAILABLE
from chrome_ocr_extract.extractor import (
    get_page_structure_with_pymupdf,
    split_text_by_pages,
    extract_chapter_text,
    load_toc_info
)

# Set up logging format
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("chrome-ocr-extract")


def check_and_install_playwright(force: bool = False) -> bool:
    """Check if Playwright and Chromium are installed, and guide the user if not."""
    if not PLAYWRIGHT_AVAILABLE:
        click.secho("Error: Playwright python package is not imported. Please install it first:", fg="red", err=True)
        click.secho("  pip install playwright", fg="yellow", err=True)
        return False

    if not PYPERCLIP_AVAILABLE:
        click.secho("Error: pyperclip python package is not imported. Please install it first:", fg="red", err=True)
        click.secho("  pip install pyperclip", fg="yellow", err=True)
        return False

    from playwright.sync_api import sync_playwright
    
    try:
        if not force:
            logger.info("Verifying Playwright Chrome/Chromium installation...")
            with sync_playwright() as p:
                # Test launching headless
                browser = p.chromium.launch(headless=True)
                browser.close()
            click.secho("✓ Playwright and Chrome/Chromium are correctly installed and ready!", fg="green")
            return True
    except Exception as e:
        err_msg = str(e)
        if "Executable doesn't exist" in err_msg or "playwright install" in err_msg or force:
            click.secho("! Playwright Chrome/Chromium binary was not found or is incomplete.", fg="yellow")
            if click.confirm("Would you like to install Chromium for Playwright now? (Runs: python -m playwright install chromium)"):
                try:
                    click.echo("Installing Chromium... This may take a couple of minutes.")
                    subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
                    click.secho("✓ Chromium installed successfully!", fg="green")
                    return True
                except subprocess.CalledProcessError as sub_err:
                    click.secho(f"Error during installation: {sub_err}", fg="red", err=True)
                    return False
            else:
                click.secho("Please run 'python -m playwright install chromium' manually before using this tool.", fg="yellow", err=True)
                return False
        else:
            click.secho(f"Unexpected error checking Playwright: {e}", fg="red", err=True)
            return False


@click.group(invoke_without_command=True)
@click.pass_context
def main(ctx):
    """Generic PDF text extraction tool using Chrome's built-in ScreenAI OCR."""
    if ctx.invoked_subcommand is None:
        # If no subcommand is specified, show help
        click.echo(ctx.get_help())


@main.command()
@click.option("--force", is_flag=True, help="Force re-running the installation of Playwright Chromium.")
def setup(force):
    """Check environment requirements and install necessary Playwright binaries."""
    check_and_install_playwright(force=force)


@main.command()
@click.argument("input_path", type=click.Path(exists=True, file_okay=True, dir_okay=True, path_type=Path))
@click.option("-o", "--output-dir", type=click.Path(path_type=Path), default=Path("./output"), help="Directory where extracted text will be saved.")
@click.option("--toc", type=click.Path(exists=True, file_okay=True, dir_okay=False, path_type=Path), help="Path to Table of Contents JSON file for chapter splitting.")
@click.option("--profile-dir", type=click.Path(path_type=Path), help="Path to Chrome profile dir (persistent user cache).")
@click.option("--check-interval", type=float, default=4.0, help="Interval in seconds for clipboard check polling.")
@click.option("--stable-checks", type=int, default=2, help="Number of stable checks required to finish.")
@click.option("--stable-interval", type=float, default=60.0, help="Seconds between stability checks.")
@click.option("--min-wait", type=float, default=60.0, help="Minimum seconds to wait before evaluating stability.")
@click.option("--max-wait", type=float, default=600.0, help="Max timeout in seconds to wait for OCR completion.")
@click.option("--verbose", is_flag=True, help="Print verbose progress updates during OCR.")
@click.option("--quiet", is_flag=True, help="Suppress non-error logging.")
def extract(
    input_path: Path,
    output_dir: Path,
    toc: Optional[Path],
    profile_dir: Optional[Path],
    check_interval: float,
    stable_checks: int,
    stable_interval: float,
    min_wait: float,
    max_wait: float,
    verbose: bool,
    quiet: bool
):
    """Extract text from a single PDF file or a directory of PDFs."""
    # Handle logging verbosity
    if quiet:
        logging.getLogger().setLevel(logging.ERROR)
    elif verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    else:
        logging.getLogger().setLevel(logging.INFO)

    # First, verify environment setup
    if not PLAYWRIGHT_AVAILABLE or not PYPERCLIP_AVAILABLE:
        click.secho("Error: Missing package dependencies. Run setup subcommand first.", fg="red", err=True)
        sys.exit(1)

    # Simple verify launch
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            # Just test if launch is possible, raises if browser not installed
            browser = p.chromium.launch(headless=True)
            browser.close()
    except Exception as launch_err:
        click.secho(f"Error: Playwright Chromium launch failed: {launch_err}", fg="red", err=True)
        click.secho("Please run setup to install browser binaries: chrome-ocr-extract setup", fg="yellow", err=True)
        sys.exit(1)

    # Find PDFs to process
    pdf_files = []
    if input_path.is_file():
        if input_path.suffix.lower() == '.pdf':
            pdf_files.append(input_path)
        else:
            click.secho(f"Error: {input_path} is not a PDF file.", fg="red", err=True)
            sys.exit(1)
    elif input_path.is_dir():
        pdf_files = sorted([p for p in input_path.iterdir() if p.is_file() and p.suffix.lower() == '.pdf'])
        if not pdf_files:
            click.echo(f"No PDF files found in directory {input_path}")
            sys.exit(0)

    # Ensure output directory exists
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load TOC info if provided
    toc_info = None
    if toc:
        try:
            toc_info = load_toc_info(toc)
            click.echo(f"Loaded TOC from {toc} with {len(toc_info.get('chapters', {}))} chapters defined.")
        except Exception as e:
            click.secho(f"Error loading TOC JSON: {e}", fg="red", err=True)
            sys.exit(1)

    # Process each PDF
    for idx, pdf in enumerate(pdf_files, 1):
        click.secho(f"\n[{idx}/{len(pdf_files)}] Processing {pdf.name}...", fg="cyan", bold=True)
        try:
            # 1. Page structure analysis with PyMuPDF
            page_structure = get_page_structure_with_pymupdf(pdf)
            total_pages = len(page_structure)
            logger.info(f"PDF page count: {total_pages}")

            # 2. OCR text extraction with Chrome
            logger.info("Starting Chrome OCR extraction (this launches Chrome in the background)...")
            full_text = extract_pdf_with_chrome_ocr(
                pdf_path_or_url=str(pdf),
                profile_dir=profile_dir,
                check_interval=check_interval,
                stable_checks=stable_checks,
                stable_interval=stable_interval,
                min_wait=min_wait,
                max_wait_seconds=max_wait,
                verbose=verbose
            )

            # 3. Clean and parse
            pages = split_text_by_pages(full_text, page_structure, total_pages)
            
            # 4. Save results
            base_name = pdf.stem
            
            if toc_info and 'chapters' in toc_info:
                # Chapter-split save
                chapters_dir = output_dir / f"{base_name}_chapters"
                chapters_dir.mkdir(parents=True, exist_ok=True)
                
                click.echo(f"Splitting into chapters and saving to {chapters_dir}...")
                
                chapters = toc_info['chapters']
                for ch_num_str, ch_info in sorted(chapters.items(), key=lambda x: int(x[0])):
                    ch_num = int(ch_num_str)
                    ch_title = ch_info.get('title', f"Chapter {ch_num}")
                    # Sanitize filename
                    safe_title = "".join([c if c.isalnum() or c in (' ', '_', '-') else '_' for c in ch_title]).strip()
                    
                    ch_text = extract_chapter_text(pages, ch_info)
                    
                    output_file = chapters_dir / f"chapter_{ch_num:02d}_{safe_title}.txt"
                    with open(output_file, 'w', encoding='utf-8') as f:
                        f.write(ch_text)
                    logger.info(f"✓ Saved Chapter {ch_num}: {output_file.name}")
            else:
                # Save full single file
                output_file = output_dir / f"{base_name}_extracted.txt"
                click.echo(f"Saving full extracted text to {output_file}...")
                with open(output_file, 'w', encoding='utf-8') as f:
                    # Write out pages joined by double newlines with page break markers
                    for page in pages:
                        f.write(f"--- Page {page['page_num']} ---\n")
                        f.write(page['text'])
                        f.write("\n\n")
                click.secho(f"✓ Successfully saved: {output_file.name}", fg="green")

        except Exception as e:
            click.secho(f"Failed to process {pdf.name}: {e}", fg="red", err=True)
            # Log traceback for deep debugging if verbose is on
            if verbose:
                import traceback
                traceback.print_exc()
            continue

    click.secho("\nAll done!", fg="green", bold=True)


if __name__ == "__main__":
    main()
