"""Analytics Cloud (Trackier Publisher API v2) Live Campaign Explorer Service.
Direct integration with https://api.trackier.com/v2/publisher/campaigns.
"""

import os
from pathlib import Path
import re
import time
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv
import requests
from requests.adapters import HTTPAdapter

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

TRACKIER_CAMPAIGNS_URL = "https://api.trackier.com/v2/publisher/campaigns"
DEFAULT_ANALYTICS_CLOUD_KEY = "6b1f8e6ae507547a34765c214ad6b1f8e6ae50b8"


class AnalyticsCloudCampaignService:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("ANALYTICS_CLOUD_API_KEY") or DEFAULT_ANALYTICS_CLOUD_KEY
        self.session = requests.Session()
        adapter = HTTPAdapter(pool_connections=10, pool_maxsize=10, max_retries=1)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

        self._cached_campaigns: List[Dict[str, Any]] = []
        self._last_fetch: float = 0.0
        self._cache_ttl: float = 600.0
        self._total_count: int = 154

    def _normalize_campaign(self, c: Dict[str, Any]) -> Dict[str, Any]:
        cid = str(c.get("id") or "")
        title = str(c.get("title") or f"Campaign #{cid}").strip()

        clean_brand = re.sub(
            r"\b(CPS|CPA|CPC|CPI|CPL|IN|US|UK|Oct\s*\d{4}|Nov\s*\d{4}|Dec\s*\d{4})\b",
            "",
            title,
            flags=re.IGNORECASE,
        )
        clean_brand = re.sub(r"[-–_|()]+", " ", clean_brand).strip() or title

        payouts = c.get("payouts") or []
        payout_num = 0.0
        payout_display = "Commission"
        model = str(c.get("model") or "cps").upper()
        curr = str(c.get("currency") or "INR").upper()
        if payouts and isinstance(payouts, list):
            p0 = payouts[0]
            try:
                payout_num = float(p0.get("payout") or 0.0)
            except Exception:
                payout_num = 0.0
            pmodel = str(p0.get("payout_model") or "").lower()
            if "percent" in pmodel or "%" in str(p0.get("payout", "")):
                payout_display = f"{payout_num:.1f}% ({model})"
            elif curr == "INR":
                payout_display = f"₹{payout_num:,.2f} ({model})"
            else:
                payout_display = f"{payout_num:,.2f} {curr} ({model})"

        countries = c.get("countries") or ["ALL"]
        geo = ", ".join(countries[:3]) if countries else "Global"
        preview_url = c.get("preview_url") or ""
        tracking_link = c.get("tracking_link") or ""

        return {
            "id": f"analytics_cloud_{cid}",
            "network_id": "analytics_cloud",
            "network_name": "Analytics Cloud",
            "brand_name": clean_brand,
            "campaign_title": title,
            "domain": preview_url,
            "landing_page_url": preview_url,
            "image_url": "",
            "payout_display": payout_display,
            "payout_numeric": payout_num,
            "payout_type": model,
            "status": "active",
            "status_label": "Active / Approved",
            "category": "General",
            "categories_list": ["General"],
            "cookie_days": "30 Days",
            "epc_7d": "0.0",
            "tracking_url": tracking_link,
            "panel_url": "https://trackier.com",
            "publisher_url": preview_url or "https://trackier.com",
            "geo": geo,
            "description": f"Analytics Cloud (Trackier) live campaign: {title} ({payout_display}).",
        }

    def fetch_all(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        now = time.time()
        if self._cached_campaigns and not force_refresh and (now - self._last_fetch < self._cache_ttl):
            return self._cached_campaigns

        try:
            all_items: List[Dict[str, Any]] = []
            page = 1
            while page <= 5:
                resp = self.session.get(
                    TRACKIER_CAMPAIGNS_URL,
                    params={"apiKey": self.api_key, "limit": 100, "page": page},
                    timeout=8,
                )
                if resp.status_code != 200:
                    break
                data = (resp.json().get("data") or {})
                if data.get("count"):
                    self._total_count = int(data["count"])
                camps = data.get("campaigns") or []
                if not camps:
                    break
                all_items.extend(self._normalize_campaign(c) for c in camps)
                if len(all_items) >= self._total_count or len(camps) < 100:
                    break
                page += 1
            if all_items:
                self._cached_campaigns = all_items
                self._last_fetch = now
        except Exception:
            pass
        return self._cached_campaigns

    def search_campaigns(
        self,
        query: Optional[str] = None,
        status: Optional[str] = "all",
        category: Optional[str] = "all",
        country: Optional[str] = "all",
    ) -> List[Dict[str, Any]]:
        items = list(self.fetch_all())
        if status and status.lower() != "all":
            items = [x for x in items if x["status"] == status.lower()]
        if country and country.lower() != "all":
            c_up = country.strip().upper()
            items = [
                x for x in items
                if "ALL" in str(x.get("geo", "")).upper()
                or "GLOBAL" in str(x.get("geo", "")).upper()
                or c_up in str(x.get("geo", "")).upper()
            ]
        if query and query.strip():
            q = query.strip().lower()
            q_clean = q.replace(" ", "").replace("-", "")
            items = [
                x for x in items
                if q in x["brand_name"].lower()
                or q in x["campaign_title"].lower()
                or q_clean in x["brand_name"].lower().replace(" ", "").replace("-", "")
            ]
        return items
