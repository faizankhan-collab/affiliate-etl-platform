"""Affle (Affise Publisher API v3.0) Live Campaign Explorer Service.
Direct integration with https://api-affle.affise.com/3.0/offers.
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

AFFLE_API_BASE_URL = os.getenv("AFFLE_API_BASE_URL", "https://api-affle.affise.com").rstrip("/")


class AffleCampaignService:
    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.api_key = api_key or os.getenv("AFFLE_API_KEY") or "b7f2e4ee95b84afb1c448e04bb55d637"
        self.base_url = (base_url or AFFLE_API_BASE_URL).rstrip("/")

        self.session = requests.Session()
        self.session.headers.update({"API-Key": self.api_key, "Accept": "application/json"})
        adapter = HTTPAdapter(pool_connections=10, pool_maxsize=10, max_retries=1)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

        self._cache: Dict[str, tuple] = {}
        self._cache_ttl = 300.0
        self._total_count = 3891

    def _normalize_offer(self, o: Dict[str, Any]) -> Dict[str, Any]:
        oid = str(o.get("id") or o.get("offer_id") or "")
        title = str(o.get("title") or f"Offer #{oid}").strip()

        clean_brand = re.sub(r"\b(CPS|CPA|CPC|CPI|CPL|IN|US|UK|Android|iOS|Web|Mobile|Direct|Partners)\b", "", title, flags=re.IGNORECASE)
        clean_brand = re.sub(r"[-–_|()]+", " ", clean_brand).strip() or title

        payments = o.get("payments") or []
        payout_num = 0.0
        payout_display = "Commission"
        payout_type = "CPS"
        if payments and isinstance(payments, list):
            p0 = payments[0]
            try:
                payout_num = float(p0.get("revenue") or 0.0)
            except Exception:
                payout_num = 0.0
            curr = str(p0.get("currency") or "INR").upper()
            ptype = str(p0.get("type") or "fixed").lower()
            payout_type = "CPS" if "percent" in ptype else "CPA"
            if "percent" in ptype:
                payout_display = f"{payout_num:.1f}% ({payout_type})"
            elif payout_num == 0.0 and ("cps" in title.lower() or "revshare" in title.lower()):
                payout_type = "CPS"
                payout_display = "Dynamic / RevShare (CPS)"
            elif curr == "INR":
                payout_display = f"₹{payout_num:,.2f} ({payout_type})"
            else:
                payout_display = f"{payout_num:,.2f} {curr} ({payout_type})"

        cats = o.get("categories") or []
        cat_str = ", ".join(cats[:2]) if cats else "General"

        req_approval = bool(o.get("required_approval"))
        status = "apply_required" if req_approval else "active"
        status_label = "Approval Required" if req_approval else "Active"

        preview_url = o.get("preview_url") or ""
        tracking_url = o.get("link") or ""
        logo_url = o.get("logo") or ""

        countries = o.get("countries") or []
        geo = ", ".join(countries[:3]) if countries else "Global"

        epc_val = str(o.get("epc") or o.get("affiliate_epc") or "0.0")

        return {
            "id": f"affle_{oid}",
            "network_id": "affle",
            "network_name": "Affle",
            "brand_name": clean_brand,
            "campaign_title": title,
            "domain": preview_url,
            "landing_page_url": preview_url,
            "image_url": logo_url,
            "payout_display": payout_display,
            "payout_numeric": payout_num,
            "payout_type": payout_type,
            "status": status,
            "status_label": status_label,
            "category": cat_str,
            "categories_list": cats or ["General"],
            "cookie_days": "30 Days",
            "epc_7d": epc_val,
            "tracking_url": tracking_url,
            "panel_url": f"{self.base_url}/docs3.2/#/offers",
            "publisher_url": preview_url or f"{self.base_url}/docs3.2/#/offers",
            "geo": geo,
            "description": f"Affle (Affise) offer: {title} ({payout_display}).",
        }

    def search_campaigns(
        self,
        query: Optional[str] = None,
        status: Optional[str] = "all",
        category: Optional[str] = "all",
        country: Optional[str] = "all",
        page: int = 1,
    ) -> List[Dict[str, Any]]:
        q_clean = (query or "").strip()
        cache_key = f"{q_clean}|{status}|{category}|{country}|{page}"
        now = time.time()
        if cache_key in self._cache:
            ts, cached = self._cache[cache_key]
            if now - ts < self._cache_ttl:
                return cached

        params: Dict[str, Any] = {"limit": 40, "page": page}
        if q_clean:
            params["q"] = q_clean
        if country and country.lower() not in ("all", ""):
            params["countries[0]"] = country.upper()

        try:
            resp = self.session.get(f"{self.base_url}/3.0/offers", params=params, timeout=8)
            if resp.status_code != 200:
                return []
            data = resp.json()
            pag = data.get("pagination") or {}
            if pag.get("total_count"):
                self._total_count = int(pag["total_count"])

            raw_offers = [
                o for o in data.get("offers", [])
                if not any(t in str(o.get("title", "")).lower() for t in ("loadtest", "test_offer", "test offer", "testing offer"))
            ]
            items = [self._normalize_offer(o) for o in raw_offers]
            if status and status.lower() != "all":
                items = [x for x in items if x["status"] == status.lower()]
            if category and category.lower() != "all":
                items = [x for x in items if category.lower() in x["category"].lower()]

            self._cache[cache_key] = (now, items)
            return items
        except Exception:
            return []
