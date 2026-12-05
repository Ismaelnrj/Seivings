"""Seivings: transform screenshots, scans, PDFs and documents into compact
text or code that keeps the whole picture, so LLMs spend fewer tokens."""

from .core import SUPPORTED, Result, convert, convert_image

__version__ = "0.2.1"
__all__ = ["convert", "convert_image", "Result", "SUPPORTED", "__version__"]
