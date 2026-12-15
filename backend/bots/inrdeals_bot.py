"""Automated Ingestion Bot for INRDeals (Publisher REST API).
Fetches campaign-level clicks, conversions, sales, and commissions directly from:
POST https://publisher.inrdeals.com/api/publisher/performance/campaigns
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

INRDEALS_PERFORMANCE_URL = "https://publisher.inrdeals.com/api/publisher/performance/campaigns"
DEFAULT_INRDEALS_API_KEY = "43c6c36952d81f0e37164e18538ad4c7"
DOWNLOADS_DIR = BASE_DIR / "downloads"
SAMPLE_DIR = BASE_DIR / "backend" / "sample_data"
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE_DIR.mkdir(parents=True, exist_ok=True)


class InrdealsBot:
    def __init__(
        self,
        api_key: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        headless: bool = True,
    ):
        self.api_key = api_key or os.getenv("INRDEALS_API_KEY") or DEFAULT_INRDEALS_API_KEY
        self.username = username or os.getenv("INRDEALS_USERNAME")
        self.password = password or os.getenv("INRDEALS_PASSWORD")
        self.headless = headless

    async def fetch_campaign_report(
        self,
        start_date: str = "2026-12-01",
        end_date: str = "2026-12-14",
    ) -> Tuple[bytes, str, pd.DataFrame]:
        """Query INRDeals official Publisher API for the given date range."""
        print(f"📡 Querying INRDeals Publisher API for: {start_date} to {end_date}...")

        def _do_fetch() -> List[Dict[str, Any]]:
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
                "x-auth-token": self.api_key,
            }
            payload = {
                "from": start_date,
                "to": end_date,
            }
            resp = requests.post(
                INRDEALS_PERFORMANCE_URL,
                headers=headers,
                json=payload,
                timeout=15,
            )
            if resp.status_code != 200:
                if resp.status_code == 403 and ("just a moment" in resp.text.lower() or "<!doctype" in resp.text.lower()):
                    raise RuntimeError(
                        "INRDeals (Cloudflare) blocked Render's server IP (HTTP 403). Run INRDeals sync locally or upload the CSV export from publisher.inrdeals.com."
                    )
                raise RuntimeError(
                    f"INRDeals API query failed (HTTP {resp.status_code}): {resp.text[:150]}"
                )
            res_json = resp.json()
            if not res_json.get("success", False):
                raise RuntimeError(f"INRDeals API error: {res_json.get('error')}")

            rows: List[Dict[str, Any]] = []
            for item in res_json.get("data", []):
                camp = item.get("campaign") or {}
                conv = item.get("conversions") or {}
                sales = item.get("sales") or {}
                comm = item.get("commission") or {}

                # Use valid commission (pending + verified, excluding failed)
                valid_comm = float(comm.get("valid") or comm.get("total") or 0.0)
                valid_conv = int(float(conv.get("valid") or conv.get("total") or 0))
                valid_sales = float(sales.get("valid") or sales.get("total") or 0.0)

                rows.append(
                    {
                        "Campaign ID": str(camp.get("id") or ""),
                        "Campaign": str(camp.get("name") or "Unknown Campaign").strip(),
                        "Status": str(camp.get("status") or "active"),
                        "Clicks": int(float(item.get("clicks") or 0)),
                        "Conversions": valid_conv,
                        "Pending Conversions": int(float(conv.get("pending") or 0)),
                        "Verified Conversions": int(float(conv.get("verified") or 0)),
                        "Sale Amount": round(valid_sales, 2),
                        "Payout": round(valid_comm, 2),
                        "EPC": float(item.get("epc") or 0.0),
                        "Currency": "INR",
                    }
                )
            return rows

        records = await asyncio.to_thread(_do_fetch)
        print(f"✅ INRDeals API returned {len(records)} campaign records.")

        if records:
            df = pd.DataFrame(records)
        else:
            df = pd.DataFrame(
                columns=[
                    "Campaign ID",
                    "Campaign",
                    "Status",
                    "Clicks",
                    "Conversions",
                    "Pending Conversions",
                    "Verified Conversions",
                    "Sale Amount",
                    "Payout",
                    "EPC",
                    "Currency",
                ]
            )

        filename = f"inrdeals_campaigns_{start_date}_to_{end_date}.csv"
        save_path = DOWNLOADS_DIR / filename
        df.to_csv(save_path, index=False)

        live_csv_path = SAMPLE_DIR / "inrdeals_bot_live.csv"
        df.to_csv(live_csv_path, index=False)

        csv_bytes = df.to_csv(index=False).encode("utf-8")
        return csv_bytes, filename, df
