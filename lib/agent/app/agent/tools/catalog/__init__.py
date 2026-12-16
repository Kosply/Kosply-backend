"""
@title Catalog tools package
@notice Read-only catalog search with filters, plus one-product detail.
"""

from .catalog import get_product_detail, search_catalog

__all__ = ["get_product_detail", "search_catalog"]
