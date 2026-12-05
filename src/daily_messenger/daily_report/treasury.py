"""Daily Treasury par-yield changes from the US Treasury's public CSV."""

from __future__ import annotations

import csv
import io
import math
from datetime import date, datetime, timedelta

import requests

from daily_messenger.source_acquisition import acquisition_request

from .treasury_calendar import expected_observation_date

TREASURY_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/all/{month}?_format=csv&field_tdr_date_value_month={month}"
    "&page=&type=daily_treasury_yield_curve"
)
TENORS = {"2y": "2 Yr", "5y": "5 Yr", "10y": "10 Yr", "30y": "30 Yr"}


def source_url(market_date: date) -> str:
    return TREASURY_URL.format(month=market_date.strftime("%Y%m"))


def _rows(csv_text: str) -> dict[date, dict[str, float]]:
    result: dict[date, dict[str, float]] = {}
    for row in csv.DictReader(io.StringIO(csv_text)):
        try:
            day = datetime.strptime(row["Date"], "%m/%d/%Y").date()
            rates = {tenor: float(row[column]) for tenor, column in TENORS.items()}
        except (KeyError, TypeError, ValueError):
            continue
        if all(math.isfinite(value) for value in rates.values()):
            result[day] = rates
    return result


def _fetch_csv(market_date: date) -> dict[date, dict[str, float]]:
    with acquisition_request("treasury_csv") as evidence:
        response = requests.get(source_url(market_date), timeout=45)
        evidence.response(response)
        response.raise_for_status()
        observations = _rows(response.text)
        evidence.observations([day.isoformat() for day in observations])
        return observations


def fetch_treasury_yield_observations(market_date: date) -> dict[str, dict[str, float]] | None:
    """Return same-day levels and prior-observation moves from one official curve fetch."""
    prior_date = expected_observation_date(market_date - timedelta(days=1))
    try:
        observations = _fetch_csv(market_date)
        if prior_date.month != market_date.month or prior_date.year != market_date.year:
            observations.update(_fetch_csv(prior_date))
    except (requests.RequestException, csv.Error):
        return None
    if market_date not in observations:
        return None
    if prior_date not in observations:
        return None
    prior = observations[prior_date]
    current = observations[market_date]
    return {
        tenor: {
            "level_percent": current[tenor],
            "previous_level_percent": prior[tenor],
            "change_bp": round((current[tenor] - prior[tenor]) * 100, 2),
        }
        for tenor in TENORS
    }


def fetch_treasury_yield_changes(market_date: date) -> dict[str, float] | None:
    """Return same-day basis-point moves, or None when observations are incomplete."""
    observations = fetch_treasury_yield_observations(market_date)
    if observations is None:
        return None
    return {tenor: row["change_bp"] for tenor, row in observations.items()}
