"""
Property-based tests for the models module.

These tests verify the correctness properties defined in the design document
for data model round-trip consistency.
"""
import pytest
from hypothesis import given, strategies as st, settings
from datetime import datetime

from src.models.deal import Deal
from src.models.wishlist_item import WishlistItem


# Custom strategies for generating valid model data
store_strategy = st.sampled_from(["Steam", "Epic Games", "GOG", "steam", "epic games", "gog"])
safe_string = st.text(
    alphabet=st.characters(
        whitelist_categories=('L', 'N', 'P', 'S', 'Z'),
        blacklist_characters='{}\x00'
    ),
    min_size=1,
    max_size=100
).filter(lambda x: len(x.strip()) > 0)

price_strategy = st.one_of(
    st.just("Free"),
    st.builds(lambda x: f"${x:.2f}", st.floats(min_value=0.01, max_value=999.99, allow_nan=False, allow_infinity=False)),
    st.builds(lambda x: f"Rp {x:,.0f}", st.floats(min_value=1000, max_value=9999999, allow_nan=False, allow_infinity=False)),
)

datetime_strategy = st.datetimes(
    min_value=datetime(2020, 1, 1),
    max_value=datetime(2030, 12, 31)
)


class TestDealRoundTrip:
    """
    Property 3: Data Model Round-Trip Consistency (Deal)
    
    *For any* valid Deal object, converting to dictionary via `to_dict()` 
    and back via `from_dict()` SHALL produce an equivalent object.
    
    **Validates: Requirements 10.1, 10.2, 10.3, 10.4, 10.5**
    Feature: bot-improvements, Property 3: Data Model Round-Trip Consistency
    """
    
    @given(
        title=safe_string,
        store=store_strategy,
        price=price_strategy,
        discount_percent=st.integers(min_value=0, max_value=100),
        thumbnail=st.one_of(st.just(""), safe_string),
        genres=st.one_of(st.just("Unknown"), safe_string),
        duration=st.one_of(st.just(""), safe_string),
        app_id=st.one_of(st.none(), st.text(alphabet="0123456789", min_size=1, max_size=10)),
        region=st.sampled_from(["us", "id", "jp", "eu", "gb"]),
        is_free=st.booleans(),
        is_all_time_low=st.booleans(),
        fetched_at=datetime_strategy
    )
    @settings(max_examples=100)
    def test_deal_round_trip(
        self,
        title: str,
        store: str,
        price: str,
        discount_percent: int,
        thumbnail: str,
        genres: str,
        duration: str,
        app_id: str,
        region: str,
        is_free: bool,
        is_all_time_low: bool,
        fetched_at: datetime
    ):
        """
        For any valid Deal, to_dict() then from_dict() should produce 
        an equivalent Deal object.
        """
        # Create original Deal
        original = Deal(
            title=title,
            store=store,
            price=price,
            discount_percent=discount_percent,
            thumbnail=thumbnail,
            genres=genres,
            duration=duration,
            app_id=app_id,
            region=region,
            is_free=is_free,
            is_all_time_low=is_all_time_low,
            fetched_at=fetched_at
        )
        
        # Round-trip: to_dict -> from_dict
        dict_repr = original.to_dict()
        restored = Deal.from_dict(dict_repr)
        
        # Verify all fields match
        assert restored.title == original.title, f"title mismatch: {restored.title} != {original.title}"
        assert restored.store == original.store, f"store mismatch: {restored.store} != {original.store}"
        assert restored.price == original.price, f"price mismatch: {restored.price} != {original.price}"
        assert restored.discount_percent == original.discount_percent, f"discount_percent mismatch"
        assert restored.thumbnail == original.thumbnail, f"thumbnail mismatch"
        assert restored.genres == original.genres, f"genres mismatch"
        assert restored.duration == original.duration, f"duration mismatch"
        assert restored.app_id == original.app_id, f"app_id mismatch"
        assert restored.region == original.region, f"region mismatch"
        assert restored.is_free == original.is_free, f"is_free mismatch"
        assert restored.is_all_time_low == original.is_all_time_low, f"is_all_time_low mismatch"
        assert restored.fetched_at == original.fetched_at, f"fetched_at mismatch"


class TestWishlistItemRoundTrip:
    """
    Property 3: Data Model Round-Trip Consistency (WishlistItem)
    
    *For any* valid WishlistItem object, converting to dictionary via `to_dict()` 
    and back via `from_dict()` SHALL produce an equivalent object.
    
    **Validates: Requirements 10.1, 10.2, 10.3, 10.4, 10.5**
    Feature: bot-improvements, Property 3: Data Model Round-Trip Consistency
    """
    
    @given(
        title=safe_string,
        added_at=datetime_strategy,
        notify=st.booleans(),
        notified=st.booleans(),
        notified_at=st.one_of(st.none(), datetime_strategy),
        last_checked=st.one_of(st.none(), datetime_strategy),
        store=st.one_of(st.just(""), store_strategy)
    )
    @settings(max_examples=100)
    def test_wishlist_item_round_trip(
        self,
        title: str,
        added_at: datetime,
        notify: bool,
        notified: bool,
        notified_at: datetime,
        last_checked: datetime,
        store: str
    ):
        """
        For any valid WishlistItem, to_dict() then from_dict() should produce 
        an equivalent WishlistItem object.
        """
        # Create original WishlistItem
        original = WishlistItem(
            title=title,
            added_at=added_at,
            notify=notify,
            notified=notified,
            notified_at=notified_at,
            last_checked=last_checked,
            store=store
        )
        
        # Round-trip: to_dict -> from_dict
        dict_repr = original.to_dict()
        restored = WishlistItem.from_dict(dict_repr)
        
        # Verify all fields match
        assert restored.title == original.title, f"title mismatch: {restored.title} != {original.title}"
        assert restored.added_at == original.added_at, f"added_at mismatch"
        assert restored.notify == original.notify, f"notify mismatch"
        assert restored.notified == original.notified, f"notified mismatch"
        assert restored.notified_at == original.notified_at, f"notified_at mismatch"
        assert restored.last_checked == original.last_checked, f"last_checked mismatch"
        assert restored.store == original.store, f"store mismatch"
