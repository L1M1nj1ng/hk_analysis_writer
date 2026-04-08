"""
Utilities reserved for stock-data quarterly standardization.

This module is intentionally lightweight for now. It exists to reserve a
dedicated location for balance-sheet / point-in-time metrics such as net
assets, so they do not get mixed into the flow-data split pipeline.
"""


def normalize_stock_quarterly(*args, **kwargs):
    raise NotImplementedError(
        "Stock-data quarterly processing is reserved in stock/stock_quarterly.py "
        "and will be implemented when the net-asset workflow is migrated from notebook."
    )
