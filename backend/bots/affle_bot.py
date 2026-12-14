"""Automated Ingestion Bot for Affle (Affise Publisher API v3.0).
Fetches campaign-level traffic, conversions, and payouts directly from:
https://api-affle.affise.com/3.0/stats/getbyprogram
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

AFFLE_API_BASE_URL = os.getenv("AFFLE_API_BASE_URL", "https://api-affle.affise.com").rstrip("/")
DOWNLOADS_DIR = BASE_DIR / "downloads"
SAMPLE_DIR = BASE_DIR / "backend" / "sample_data"
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
SAMPLE_DIR.mkdir(parents=True, exist_ok=True)


class AffleBot:
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.api_key = api_key or os.getenv("AFFLE_API_KEY") or "b7f2e4ee95b84afb1c448e04bb55d637"
        self.base_url = (base_url or AFFLE_API_BASE_URL).rstrip("/")

    async def fetch_campaign_report(
        self,
        start_date: str = "2026-11-01",
        end_date: str = "2026-11-30",
    ) -> Tuple[bytes, str, pd.DataFrame]:
        """Query Affle Affise 3.0 /stats/getbyprogram for the given date range."""
        print(f"📡 Querying Affle (Affise API) for: {start_date} to {end_date}...")

        def _do_fetch() -> List[Dict[str, Any]]:
            headers = {
                "API-Key": self.api_key,
                "Accept": "application/json",
            }
            all_rows: List[Dict[str, Any]] = []
            page = 1
            while True:
                params = {
                    "filter[date_from]": start_date,
                    "filter[date_to]": end_date,
                    "limit": 100,
                    "page": page,
                }
                resp = requests.get(
                    f"{self.base_url}/3.0/stats/getbyprogram",
                    params=params,
                    headers=headers,
                    timeout=15,
                )
                if resp.status_code != 200:
                    raise RuntimeError(
                        f"Affle API query failed (HTTP {resp.status_code}): {resp.text[:150]}"
                    )
                payload = resp.json()
                stats = payload.get("stats", [])
                if not stats:
                    break
                for item in stats:
                    offer = (item.get("slice") or {}).get("offer") or {}
                    traffic = item.get("traffic") or {}
                    actions = item.get("actions") or {}
                    total_act = actions.get("total") or {}
                    conf_act = actions.get("confirmed") or {}

                    rev = float(total_act.get("revenue") or 0.0)
                    if rev == 0.0:
                        rev = float(traffic.get("revenue") or 0.0)

                    all_rows.append(
                        {
                            "Offer ID": str(offer.get("id") or offer.get("offer_id") or ""),
                            "Campaign": str(offer.get("title") or "Unknown Offer").strip(),
                            "Clicks": int(float(traffic.get("raw") or 0)),
                            "Unique Clicks": int(float(traffic.get("uniq") or 0)),
                            "Conversions": int(float(total_act.get("count") or 0)),
                            "Confirmed Conversions": int(float(conf_act.get("count") or 0)),
                            "Payout": round(rev, 2),
                            "Currency": "INR",
                        }
                    )

                pag = payload.get("pagination") or {}
                total_count = int(pag.get("total_count") or len(all_rows))
                if page * 100 >= total_count or len(stats) < 100:
                    break
                page += 1
            return all_rows

        records = await asyncio.to_thread(_do_fetch)
        print(f"✅ Affle API returned {len(records)} campaign records.")

        if records:
            df = pd.DataFrame(records)
        else:
            df = pd.DataFrame(
                columns=[
                    "Offer ID",
                    "Campaign",
                    "Clicks",
                    "Unique Clicks",
                    "Conversions",
                    "Confirmed Conversions",
                    "Payout",
                    "Currency",
                ]
            )

        filename = f"affle_campaigns_{start_date}_to_{end_date}.csv"
        save_path = DOWNLOADS_DIR / filename
        df.to_csv(save_path, index=False)

        live_csv_path = SAMPLE_DIR / "affle_bot_live.csv"
        df.to_csv(live_csv_path, index=False)

        csv_bytes = df.to_csv(index=False).encode("utf-8")
        return csv_bytes, filename, df
