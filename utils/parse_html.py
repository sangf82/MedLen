from markdownify import markdownify as md

class ContentFormatter:
    """Utility to format and clean OCR outputs."""

    @staticmethod
    def to_markdown(html: str) -> str:
        """Convert HTML content to Markdown."""
        # Use markdownify to convert all HTML content to Markdown
        # heading_style="ATX" ensures headers use # syntax
        return md(html, heading_style="ATX")
