"""Valorant rank: pure helpers (no network)."""

from __future__ import annotations

import base64
import json

import pytest

from core.models import RankInfo
from services import valorant_rank as vr


@pytest.mark.parametrize(
    "tier, expected",
    [
        (0, "Unranked"),
        (3, "Iron 1"),
        (5, "Iron 3"),
        (12, "Gold 1"),
        (13, "Gold 2"),
        (24, "Immortal 1"),
        (27, "Radiant"),
        (999, "Unranked"),
    ],
)
def test_tier_name(tier, expected):
    assert vr.tier_name(tier) == expected


@pytest.mark.parametrize(
    "region, shard",
    [("eu", "eu"), ("EU", "eu"), ("na", "na"), ("latam", "na"), ("br", "na"),
     ("ap", "ap"), ("kr", "kr"), ("", "na"), ("mars", "na")],
)
def test_shard_for_region(region, shard):
    assert vr.shard_for_region(region) == shard


def test_client_platform_decodes_to_known_json():
    decoded = json.loads(base64.b64decode(vr.client_platform()))
    assert decoded["platformOS"] == "Windows"


def test_decode_jwt_payload_reads_sub():
    payload = base64.urlsafe_b64encode(json.dumps({"sub": "puuid-1"}).encode()).decode().rstrip("=")
    token = f"header.{payload}.sig"
    assert vr.decode_jwt_payload(token)["sub"] == "puuid-1"
    assert vr.decode_jwt_payload("not-a-jwt") == {}
    assert vr.decode_jwt_payload("") == {}


def test_parse_mmr_prefers_latest_competitive_update():
    data = {"LatestCompetitiveUpdate": {"TierAfterUpdate": 13, "RankedRatingAfterUpdate": 45}}
    assert vr.parse_mmr(data) == (13, 45)


def test_parse_mmr_falls_back_to_season_skill():
    data = {
        "LatestCompetitiveUpdate": {"TierAfterUpdate": 0, "RankedRatingAfterUpdate": 0},
        "QueueSkills": {
            "competitive": {
                "SeasonalInfoBySeason": {
                    "s1": {"CompetitiveTier": 11, "RankedRating": 20},
                    "s2": {"CompetitiveTier": 12, "RankedRating": 60},
                }
            }
        },
    }
    assert vr.parse_mmr(data) == (12, 60)


def test_parse_mmr_handles_unranked_and_garbage():
    assert vr.parse_mmr({}) == (0, 0)
    assert vr.parse_mmr({"LatestCompetitiveUpdate": {}}) == (0, 0)
    assert vr.parse_mmr(None) == (0, 0)


def test_rank_info_label():
    assert RankInfo(13, "Gold 2", 45).label() == "Gold 2 · 45 RR"
    assert RankInfo(0, "Unranked", 0).label() == "Unranked"
