"""Lazy extractor exports."""

__all__ = ["PDFExtractor", "ImageExtractor", "STEPExtractor"]


def __getattr__(name):
    if name == "PDFExtractor":
        from .pdf_extractor import PDFExtractor

        return PDFExtractor
    if name == "ImageExtractor":
        from .image_extractor import ImageExtractor

        return ImageExtractor
    if name == "STEPExtractor":
        from .step_extractor import STEPExtractor

        return STEPExtractor
    raise AttributeError(name)
