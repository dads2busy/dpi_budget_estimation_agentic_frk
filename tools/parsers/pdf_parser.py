# tools/parsers/pdf_parser.py
"""PDF parsers for DoD R-1 exhibits using Docling and pdfplumber."""

from pathlib import Path

from config import logger

from .pdf_helpers import extract_account_from_row, extract_accounts_from_markdown


def parse_r1_pdf(file_path: str, fiscal_year: int) -> list[dict]:
    """
    Parse R-1 PDF file.

    Uses Docling (AI-powered) or pdfplumber (lightweight).

    Args:
        file_path: Path to R-1 PDF file
        fiscal_year: Fiscal year

    Returns:
        List of budget account dictionaries
    """
    logger.info(f"Parsing PDF: {file_path}")

    # Try Docling first
    try:
        accounts = parse_r1_pdf_with_docling(file_path, fiscal_year)
        if accounts and len(accounts) > 50:
            logger.info(f"✓ Docling extracted {len(accounts)} accounts")
            return accounts
    except ImportError:
        logger.info("Docling not installed, trying pdfplumber...")
    except Exception as e:
        logger.warning(f"Docling failed: {e}")

    # Fallback to pdfplumber
    try:
        accounts = parse_r1_pdf_with_pdfplumber(file_path, fiscal_year)
        if accounts:
            logger.info(f"✓ pdfplumber extracted {len(accounts)} accounts")
            return accounts
    except ImportError:
        logger.info("pdfplumber not installed")
    except Exception as e:
        logger.warning(f"pdfplumber failed: {e}")

    raise NotImplementedError(
        f"PDF parsing failed for {file_path}\nInstall parsers: uv pip install docling pdfplumber"
    )


def parse_r1_pdf_with_docling(file_path: str, fiscal_year: int) -> list[dict]:
    """Parse using Docling (AI-powered document understanding)."""
    from docling.document_converter import DocumentConverter

    logger.info(f"Parsing PDF with Docling: {file_path}")

    converter = DocumentConverter()
    result = converter.convert(file_path)
    markdown = result.document.export_to_markdown()

    logger.info("Docling extracted document successfully")

    accounts = extract_accounts_from_markdown(markdown, fiscal_year)
    logger.info(f"Extracted {len(accounts)} accounts from PDF using Docling")

    return accounts


def parse_r1_pdf_with_pdfplumber(file_path: str, fiscal_year: int) -> list[dict]:
    """Parse using pdfplumber (table extraction)."""
    import pdfplumber

    logger.info(f"Parsing PDF with pdfplumber: {file_path}")

    accounts = []

    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables():
                if not table or len(table) < 2:
                    continue

                for row in table[1:]:  # Skip header
                    account = extract_account_from_row(row, fiscal_year, source="pdfplumber")
                    if account:
                        accounts.append(account)

    logger.info(f"Parsed {len(accounts)} accounts from PDF")
    return accounts
