"""Rendering of configuration values for Discord output."""

# Config keys whose values are credentials and must never be echoed back to Discord.
SENSITIVE_KEY_MARKERS = ("TOKEN", "WEBHOOK", "SECRET", "PASSWORD", "API_KEY", "PRIVATE_KEY")


def is_sensitive_key(key: str) -> bool:
    """Return True when a config key holds a credential."""
    return any(marker in key.upper() for marker in SENSITIVE_KEY_MARKERS)


def format_config_value(key: str, value: object) -> str:
    """Render a config value for display, masking credentials."""
    if is_sensitive_key(key):
        return "`<redacted>`"
    return f"`{value}`"


def describe_config_changes(old_config: dict[str, object], new_config: dict[str, object]) -> list[str]:
    """Describe added, removed and changed keys, masking credentials."""
    changes: list[str] = []
    for key in set(list(old_config.keys()) + list(new_config.keys())):
        if key not in old_config:
            changes.append(f"➕ Added: `{key}` = {format_config_value(key, new_config[key])}")
        elif key not in new_config:
            changes.append(f"➖ Removed: `{key}`")
        elif old_config[key] != new_config[key]:
            changes.append(
                f"🔄 Changed: `{key}` from {format_config_value(key, old_config[key])} "
                f"to {format_config_value(key, new_config[key])}"
            )
    return changes
