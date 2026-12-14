"""Automated Ingestion Bot for Analytics Cloud (Trackier Publisher API v2).
Fetches campaign-level clicks, conversions, and payouts directly from:
https://api.trackier.com/v2/publishers/reports
"""

import asyncio
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dotenv import load_dotenv
import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

TRACKIER_REPORTS_URL = "https://api.trackier.com/v2/publishers/reports"
DEFAULT_ANALYTICS_CLOUD_KEY = "6b1f8e6ae507547a34765c214ad6b1f8e6ae50b8"
DOWNLOADS_DIR = BASE_DIR / "downloads"
SAMPLE_DIR = BASE_DIR / "backend" / "sample_data"
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE_DIR.mkdir(parents=True, exist_ok=True)


class AnalyticsCloudBot:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("ANALYTICS_CLOUD_API_KEY") or DEFAULT_ANALYTICS_CLOUD_KEY

    async def fetch_campaign_report(
        self,
        start_date: str = "2026-11-01",
        end_date: str = "2026-11-30",
    ) -> Tuple[bytes, str, pd.DataFrame]:
        """Query Analytics Cloud Trackier /v2/publishers/reports for the given date range."""
        print(f"📡 Querying Analytics Cloud (Trackier API) for: {start_date} to {end_date}...")

        def _do_fetch() -> List[Dict[str, Any]]:
            params = {
                "apiKey": self.api_key,
                "start": start_date,
                "end": end_date,
                "group[]": "campaign_name",
                "kpi[]": [
                    "clicks",
                    "approvedConversions",
                    "pendingConversions",
                    "payout",
                    "pendingPayout",
                    "saleAmount",
                ],
            }
            resp = requests.get(TRACKIER_REPORTS_URL, params=params, timeout=15)
            if resp.status_code != 200:
                raise RuntimeError(
                    f"Analytics Cloud API failed (HTTP {resp.status_code}): {resp.text[:150]}"
                )
            payload = resp.json()
            rows: List[Dict[str, Any]] = []
            for rec in payload.get("records", []):
                cname = str(rec.get("campaign_name") or "Unknown Campaign").strip()
                clicks = int(float(rec.get("clicks") or 0))
                app_conv = int(float(rec.get("approvedConversions") or 0))
                pend_conv = int(float(rec.get("pendingConversions") or 0))
                total_conv = app_conv + pend_conv
                app_pay = float(rec.get("payout") or 0.0)
                pend_pay = float(rec.get("pendingPayout") or 0.0)
                total_pay = round(app_pay + pend_pay, 2)
                sale_amt = round(float(rec.get("saleAmount") or 0.0), 2)
                curr = str(rec.get("currency") or "INR").upper()

                rows.append(
                    {
                        "Campaign": cname,
                        "Clicks": clicks,
                        "Approved Conversions": app_conv,
                        "Pending Conversions": pend_conv,
                        "Conversions": total_conv,
                        "Sale Amount": sale_amt,
                        "Approved Payout": round(app_pay, 2),
                        "Pending Payout": round(pend_pay, 2),
                        "Payout": total_pay,
                        "Currency": curr,
                    }
                )
            return rows

        records = await asyncio.to_thread(_do_fetch)
        print(f"✅ Analytics Cloud API returned {len(records)} campaign records.")

        if records:
            df = pd.DataFrame(records)
        else:
            df = pd.DataFrame(
                columns=[
                    "Campaign",
                    "Clicks",
                    "Approved Conversions",
                    "Pending Conversions",
                    "Conversions",
                    "Sale Amount",
                    "Approved Payout",
                    "Pending Payout",
                    "Payout",
                    "Currency",
                ]
            )

        filename = f"analytics_cloud_campaigns_{start_date}_to_{end_date}.csv"
        save_path = DOWNLOADS_DIR / filename
        df.to_csv(save_path, index=False)

        live_csv_path = SAMPLE_DIR / "analytics_cloud_bot_live.csv"
        df.to_csv(live_csv_path, index=False)

        csv_bytes = df.to_csv(index=False).encode("utf-8")
        return csv_bytes, filename, df
