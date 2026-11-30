
import os

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from operations.models import LiveTrainSnapshot

BASE_URL = "https://railway-engine.apkscope.workers.dev"


def get_live_train_status(train_number):
    train_number = str(train_number).strip()
    cache_key = f"railway-engine:train-status:{train_number}"
    cached = cache.get(cache_key)

    if cached is not None:
        cached = dict(cached)
        cached["cached"] = True
        return cached

    api_key = os.getenv("RAILWAY_API_KEY")

    if not api_key:
        result = {
            "success": False,
            "message": "API key not configured.",
            "cached": False,
        }
        cache.set(cache_key, result, timeout=60)
        return result

    url = f"{BASE_URL}/v1/train/{train_number}/status"
    headers = {
        "x-api-key": api_key,
        "accept": "application/json",
    }

    try:
        response = requests.get(url, headers=headers, timeout=15)

        if response.status_code != 200:
            result = {
                "success": False,
                "message": "Unable to fetch train status.",
                "cached": False,
            }
            cache.set(cache_key, result, timeout=60)
            return result

        response_data = response.json()

        if response_data.get("status") not in ["SUCCESS", "STALE_DATA"]:
            result = {
                "success": False,
                "message": "Train information unavailable.",
                "cached": False,
            }
            cache.set(cache_key, result, timeout=60)
            return result

        data = response_data.get("data", {})
        fetched_at = timezone.now()
        LiveTrainSnapshot.objects.create(
            train_number=train_number,
            train_name=str(data.get("trainName") or ""),
            status=str(data.get("status") or ""),
            is_stale=response_data.get("status") == "STALE_DATA",
            raw_data=data,
            fetched_at=fetched_at,
        )
        result = {
            "success": True,
            "data": data,
            "stale": response_data.get("status") == "STALE_DATA",
            "cached": False,
            "fetched_at": fetched_at,
        }
        cache.set(
            cache_key,
            result,
            timeout=getattr(settings, "LIVE_TRAIN_CACHE_TIMEOUT", 900),
        )
        return result

    except requests.exceptions.RequestException:
        result = {
            "success": False,
            "message": "Unable to connect to Railway Engine.",
            "cached": False,
        }
        cache.set(cache_key, result, timeout=60)
        return result

    except ValueError:
        result = {
            "success": False,
            "message": "Invalid API response.",
            "cached": False,
        }
        cache.set(cache_key, result, timeout=60)
        return result
