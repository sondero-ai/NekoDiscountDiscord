"""Deal tiers shared by the store clients.

Both Steam and GOG publish a user-review count, but two orders of magnitude apart (Steam's
100k-review titles against GOG's 16k maximum), so the thresholds are per store: a tier means
"strong for this catalogue", never "strong in absolute terms". Reusing the Steam thresholds
for GOG would drop almost every GOG title into ``C``.
"""

from __future__ import annotations

TIERS: tuple[str, ...] = ("S", "A", "B", "C")

#: Steam review counts -> tier. A brand-new game with no reviews is tier ``C``.
STEAM_THRESHOLDS: tuple[tuple[int, str], ...] = ((100_000, "S"), (10_000, "A"), (1_000, "B"))

#: GOG review counts -> tier, measured on 2026-11-05 over a 50-product discounted page
#: (min 110, median 1 173, max 16 025): 3 rows at >=10k, 15 at >=2k, 38 at >=500, 12 below.
GOG_THRESHOLDS: tuple[tuple[int, str], ...] = ((10_000, "S"), (2_000, "A"), (500, "B"))

#: GOG rating (0-50 scale, i.e. stars x 10) below which a row drops one tier.
GOG_MIN_RATING = 35


def tier_from_count(
    review_count: int,
    thresholds: tuple[tuple[int, str], ...] = STEAM_THRESHOLDS,
) -> str:
    """Map a user-review count to a tier using the given store's thresholds."""
    for threshold, tier in thresholds:
        if review_count >= threshold:
            return tier
    return TIERS[-1]


def demote(tier: str) -> str:
    """Move one tier down (``S`` -> ``A`` ...); the lowest tier stands still."""
    index = TIERS.index(tier) if tier in TIERS else len(TIERS) - 1
    return TIERS[min(index + 1, len(TIERS) - 1)]


def tier_from_gog_reviews(review_count: int, rating: int | None = None) -> str:
    """GOG tier: counts against the GOG thresholds, a low rating demoting one step."""
    tier = tier_from_count(review_count, GOG_THRESHOLDS)
    if rating is not None and rating < GOG_MIN_RATING:
        tier = demote(tier)
    return tier
