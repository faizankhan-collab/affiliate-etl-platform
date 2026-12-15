"""Thryvd Affiliate Network Adapter.
Handles Thryvd (Amazon Associates / Lehlah) transaction & earnings CSV/Excel exports.
Columns supported: user_id, tracking_id, product_line, date_shipped, price, quantity, revenue, earnings
"""

import pandas as pd
from ..base import BaseNetworkAdapter, clean_currency_series, find_column


class ThryvdAdapter(BaseNetworkAdapter):
    network_name: str = "thryvd"

    def process(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(
                columns=["brand", "network", "revenue", "transactions", "original_brand", "is_matched"]
            )

        working = df.copy()

        # 1. Detect Earnings / Payout column (in Thryvd Amazon exports, 'earnings' is commission and 'revenue' is GMV/sales)
        earnings_col = find_column(
            working,
            candidates=["earnings", "payout", "commission", "affiliate earnings"],
            exclude_keywords=["rate", "cr"],
        )
        if not earnings_col:
            earnings_col = find_column(
                working,
                candidates=["revenue", "amount"],
                exclude_keywords=["sale", "price"],
            )
        if not earnings_col:
            raise ValueError(
                f"Thryvd adapter could not find Earnings/Payout column. Available columns: {list(working.columns)}"
            )

        working["_clean_rev"] = clean_currency_series(working[earnings_col])

        # 2. Detect Brand if explicitly provided, otherwise Thryvd tracking_id/product_line exports are Amazon
        brand_col = find_column(
            working,
            candidates=["brand", "merchant", "advertiser", "campaign", "store"],
            exclude_keywords=["tracking_id", "user_id", "product_line"],
        )
        if brand_col and brand_col in working.columns:
            working["_orig_brand"] = working[brand_col].astype(str).str.strip()
        else:
            working["_orig_brand"] = "Amazon"

        norm_results = working["_orig_brand"].apply(self.normalizer.normalize_brand)
        working["_norm_brand"] = norm_results.apply(lambda x: x[0])
        working["_is_matched"] = norm_results.apply(lambda x: x[1])

        # 3. Detect Quantity / Conversions (exclude negative return rows from transaction count)
        qty_col = find_column(
            working,
            candidates=["quantity", "conversions", "orders", "transactions"],
            exclude_keywords=["payout", "earnings", "revenue"],
        )
        if qty_col and qty_col in working.columns:
            qty_vals = pd.to_numeric(working[qty_col], errors="coerce").fillna(0)
            working["_clean_txs"] = qty_vals.clip(lower=0).astype(int)
        else:
            working["_clean_txs"] = (working["_clean_rev"] > 0).astype(int)

        # 4. Preserve native date column (e.g. date_shipped) if present so ETLEngine can slice by date range
        date_col = find_column(
            working,
            candidates=["date_shipped", "date", "order_date", "transaction_date"],
            exclude_keywords=[],
        )

        if date_col and date_col in working.columns:
            working["_clean_date"] = pd.to_datetime(working[date_col], errors="coerce").dt.strftime("%Y-%m-%d")
            grouped = (
                working.groupby(["_norm_brand", "_clean_date"], as_index=False, dropna=False)
                .agg(
                    revenue=("_clean_rev", "sum"),
                    transactions=("_clean_txs", "sum"),
                    original_brand=("_orig_brand", lambda x: ", ".join(sorted(set(x)))),
                    is_matched=("_is_matched", "any"),
                )
                .rename(columns={"_norm_brand": "brand", "_clean_date": "date"})
            )
            grouped["network"] = self.network_name
            return grouped[["brand", "network", "revenue", "transactions", "date", "original_brand", "is_matched"]]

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
