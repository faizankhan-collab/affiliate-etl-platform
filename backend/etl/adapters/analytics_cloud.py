"""Analytics Cloud Affiliate Network Adapter.
Handles Analytics Cloud (Trackier Publisher API v2) campaign statistics exports.
"""

import pandas as pd
from ..base import BaseNetworkAdapter, clean_currency_series, find_column


class AnalyticsCloudAdapter(BaseNetworkAdapter):
    network_name: str = "analytics cloud"

    def process(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(
                columns=["brand", "network", "revenue", "transactions", "original_brand", "is_matched"]
            )

        working = df.copy()

        brand_col = find_column(
            working,
            candidates=["campaign", "campaign name", "offer", "program", "brand"],
            exclude_keywords=["id", "status", "clicks", "conversions", "payout", "revenue", "currency"],
        )
        if not brand_col:
            raise ValueError(
                f"Analytics Cloud adapter could not find Campaign column. Available columns: {list(working.columns)}"
            )

        payout_col = find_column(
            working,
            candidates=["payout", "revenue", "total payout", "earnings"],
            exclude_keywords=["approved", "pending", "sale", "clicks", "conversions", "rate", "cr"],
        )
        if not payout_col:
            payout_col = find_column(
                working,
                candidates=["pending payout", "approved payout"],
                exclude_keywords=["clicks", "conversions"],
            )
        if not payout_col:
            raise ValueError(
                f"Analytics Cloud adapter could not find Payout column. Available columns: {list(working.columns)}"
            )

        working["_clean_rev"] = clean_currency_series(working[payout_col])

        conv_col = find_column(
            working,
            candidates=["conversions", "total conversions", "orders", "actions"],
            exclude_keywords=["approved", "pending", "payout", "revenue", "rate", "cr", "clicks"],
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
