"""Seivings: turn screenshots, scans, PDFs and documents into compact text
so LLMs spend fewer tokens reading them."""

from .core import SUPPORTED, Result, convert, convert_image

__version__ = "0.1.0"
__all__ = ["convert", "convert_image", "Result", "SUPPORTED", "__version__"]
