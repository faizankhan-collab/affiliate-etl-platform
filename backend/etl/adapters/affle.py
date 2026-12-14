"""Affle Affiliate Network Adapter.
Handles Affle (Affise API v3.0) campaign statistics and conversion exports.
"""

import pandas as pd
from ..base import BaseNetworkAdapter, clean_currency_series, find_column


class AffleAdapter(BaseNetworkAdapter):
    network_name: str = "affle"

    def process(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(
                columns=["brand", "network", "revenue", "transactions", "original_brand", "is_matched"]
            )

        working = df.copy()

        brand_col = find_column(
            working,
            candidates=["campaign", "offer", "offer title", "program", "brand", "advertiser"],
            exclude_keywords=["id", "status", "clicks", "conversions", "payout", "revenue", "currency"],
        )
        if not brand_col:
            raise ValueError(
                f"Affle adapter could not find Campaign/Offer column. Available columns: {list(working.columns)}"
            )

        payout_col = find_column(
            working,
            candidates=["payout", "revenue", "confirmed revenue", "total revenue", "earnings"],
            exclude_keywords=["clicks", "conversions", "rate", "cr"],
        )
        if not payout_col:
            raise ValueError(
                f"Affle adapter could not find Payout/Revenue column. Available columns: {list(working.columns)}"
            )

        working["_clean_rev"] = clean_currency_series(working[payout_col])

        conv_col = find_column(
            working,
            candidates=["conversions", "confirmed conversions", "total conversions", "actions", "orders"],
            exclude_keywords=["payout", "revenue", "rate", "cr", "clicks"],
        )
        if conv_col and conv_col in working.columns:
            working["_clean_txs"] = clean_currency_series(working[conv_col]).fillna(0).astype(int)
        else:
            working["_clean_txs"] = 0

        working["_orig_brand"] = working[brand_col].astype(str).str.strip()
        norm_results = working["_orig_brand"].apply(self.normalizer.normalize_brand)
        working["_norm_brand"] = norm_results.apply(lambda x: x[0])
        working["_is_matched"] = norm_results.apply(lambda x: x[1])

        grouped = (
            working.groupby("_norm_brand", as_index=False)
            .agg(
                revenue=("_clean_rev", "sum"),
                transactions=("_clean_txs", "sum"),
                original_brand=("_orig_brand", lambda x: ", ".join(sorted(set(x)))),
                is_matched=("_is_matched", "any"),
            )
            .rename(columns={"_norm_brand": "brand"})
        )
        grouped["network"] = self.network_name
        return grouped[["brand", "network", "revenue", "transactions", "original_brand", "is_matched"]]
