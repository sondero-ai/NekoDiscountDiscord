"""
Property-based tests for the locales module.

These tests verify the correctness properties defined in the design document
for message localization and interpolation.
"""
import pytest
from hypothesis import given, strategies as st, settings

from src.locales import get_message, has_message, LOCALES, get_available_languages
from src.locales import en, id as id_locale


class TestMessageLocalizationCompleteness:
    """
    Property 1: Message Localization Completeness
    
    *For any* message key that exists in the English locale, the same key 
    SHALL exist in the Indonesian locale with a non-empty value.
    
    **Validates: Requirements 2.2, 2.3, 2.4**
    Feature: bot-improvements, Property 1: Message Localization Completeness
    """
    
    @given(st.sampled_from(list(en.MESSAGES.keys())))
    @settings(max_examples=100)
    def test_all_english_keys_exist_in_indonesian(self, key: str):
        """
        For any message key in English locale, the same key must exist 
        in Indonesian locale with a non-empty value.
        """
        # The key must exist in Indonesian locale
        assert key in id_locale.MESSAGES, (
            f"Key '{key}' exists in English but not in Indonesian locale"
        )
        
        # The Indonesian message must not be empty
        id_message = id_locale.MESSAGES[key]
        assert id_message is not None and len(id_message.strip()) > 0, (
            f"Key '{key}' has empty value in Indonesian locale"
        )
    
    @given(st.sampled_from(list(id_locale.MESSAGES.keys())))
    @settings(max_examples=100)
    def test_all_indonesian_keys_exist_in_english(self, key: str):
        """
        For any message key in Indonesian locale, the same key must exist 
        in English locale (bidirectional completeness).
        """
        # The key must exist in English locale
        assert key in en.MESSAGES, (
            f"Key '{key}' exists in Indonesian but not in English locale"
        )
        
        # The English message must not be empty
        en_message = en.MESSAGES[key]
        assert en_message is not None and len(en_message.strip()) > 0, (
            f"Key '{key}' has empty value in English locale"
        )
    
    def test_locale_key_count_matches(self):
        """Both locales should have the same number of keys."""
        en_keys = set(en.MESSAGES.keys())
        id_keys = set(id_locale.MESSAGES.keys())
        
        missing_in_id = en_keys - id_keys
        missing_in_en = id_keys - en_keys
        
        assert len(missing_in_id) == 0, (
            f"Keys missing in Indonesian locale: {missing_in_id}"
        )
        assert len(missing_in_en) == 0, (
            f"Keys missing in English locale: {missing_in_en}"
        )


class TestMessageInterpolationCorrectness:
    """
    Property 2: Message Interpolation Correctness
    
    *For any* message template with placeholders and any valid set of keyword 
    arguments, the `get_message` function SHALL return a string with all 
    placeholders replaced by their corresponding values.
    
    **Validates: Requirements 2.6**
    Feature: bot-improvements, Property 2: Message Interpolation Correctness
    """
    
    # Strategy for generating safe string values for interpolation
    safe_string = st.text(
        alphabet=st.characters(
            whitelist_categories=('L', 'N', 'P', 'S'),
            blacklist_characters='{}'
        ),
        min_size=1,
        max_size=50
    ).filter(lambda x: len(x.strip()) > 0)
    
    @given(
        game_name=safe_string,
        lang=st.sampled_from(["en", "id"])
    )
    @settings(max_examples=100)
    def test_game_name_interpolation(self, game_name: str, lang: str):
        """
        For any game name and language, interpolation should replace 
        {game_name} placeholder with the actual value.
        """
        result = get_message("success.game_added", lang, game_name=game_name)
        
        # The result should contain the game name
        assert game_name in result, (
            f"Game name '{game_name}' not found in result: '{result}'"
        )
        
        # The result should not contain the placeholder
        assert "{game_name}" not in result, (
            f"Placeholder {{game_name}} still present in result: '{result}'"
        )
    
    @given(
        max_size=st.integers(min_value=1, max_value=1000),
        lang=st.sampled_from(["en", "id"])
    )
    @settings(max_examples=100)
    def test_numeric_interpolation(self, max_size: int, lang: str):
        """
        For any numeric value and language, interpolation should replace 
        {max_size} placeholder with the actual value.
        """
        result = get_message("error.wishlist_full", lang, max_size=max_size)
        
        # The result should contain the number
        assert str(max_size) in result, (
            f"Max size '{max_size}' not found in result: '{result}'"
        )
        
        # The result should not contain the placeholder
        assert "{max_size}" not in result, (
            f"Placeholder {{max_size}} still present in result: '{result}'"
        )
    
    @given(
        region=st.sampled_from(["us", "id", "jp", "eu", "gb"]),
        currency=st.sampled_from(["USD ($)", "IDR (Rp)", "JPY (¥)", "EUR (€)", "GBP (£)"]),
        lang=st.sampled_from(["en", "id"])
    )
    @settings(max_examples=100)
    def test_multiple_placeholder_interpolation(self, region: str, currency: str, lang: str):
        """
        For any combination of region and currency values, interpolation 
        should replace all placeholders correctly.
        """
        result = get_message("success.region_set", lang, region=region, currency=currency)
        
        # Both values should be present
        assert region in result, (
            f"Region '{region}' not found in result: '{result}'"
        )
        assert currency in result, (
            f"Currency '{currency}' not found in result: '{result}'"
        )
        
        # No placeholders should remain
        assert "{region}" not in result, (
            f"Placeholder {{region}} still present in result: '{result}'"
        )
        assert "{currency}" not in result, (
            f"Placeholder {{currency}} still present in result: '{result}'"
        )
    
    @given(key=st.sampled_from(list(en.MESSAGES.keys())))
    @settings(max_examples=100)
    def test_message_without_interpolation_returns_unchanged(self, key: str):
        """
        For any message key without providing kwargs, the message should 
        be returned with placeholders intact (no error).
        """
        # This should not raise an error
        result_en = get_message(key, "en")
        result_id = get_message(key, "id")
        
        # Results should be non-empty strings
        assert isinstance(result_en, str) and len(result_en) > 0
        assert isinstance(result_id, str) and len(result_id) > 0
    
    def test_fallback_to_english_for_missing_key(self):
        """
        When a key is missing in the requested language, it should 
        fall back to English.
        """
        # Add a temporary key only to English
        test_key = "_test_fallback_key_"
        original_en = en.MESSAGES.copy()
        
        try:
            en.MESSAGES[test_key] = "Test fallback message"
            
            # Should return English message when Indonesian is missing
            result = get_message(test_key, "id")
            assert result == "Test fallback message"
        finally:
            # Restore original
            en.MESSAGES.clear()
            en.MESSAGES.update(original_en)
    
    def test_returns_key_when_not_found_anywhere(self):
        """
        When a key doesn't exist in any locale, return the key itself.
        """
        nonexistent_key = "_nonexistent_key_12345_"
        result = get_message(nonexistent_key, "en")
        assert result == nonexistent_key


class TestGetAvailableLanguages:
    """Tests for the get_available_languages function."""
    
    def test_returns_list_of_languages(self):
        """Should return a list containing at least en and id."""
        languages = get_available_languages()
        assert isinstance(languages, list)
        assert "en" in languages
        assert "id" in languages
    
    def test_all_languages_have_messages(self):
        """All returned languages should have a MESSAGES dict."""
        languages = get_available_languages()
        for lang in languages:
            assert lang in LOCALES
            assert isinstance(LOCALES[lang], dict)
            assert len(LOCALES[lang]) > 0


class TestHasMessage:
    """Tests for the has_message function."""
    
    @given(key=st.sampled_from(list(en.MESSAGES.keys())))
    @settings(max_examples=50)
    def test_has_message_returns_true_for_existing_keys(self, key: str):
        """Should return True for keys that exist."""
        assert has_message(key, "en") is True
        assert has_message(key, "id") is True
    
    def test_has_message_returns_false_for_nonexistent_keys(self):
        """Should return False for keys that don't exist."""
        assert has_message("_nonexistent_key_", "en") is False
        assert has_message("_nonexistent_key_", "id") is False
