"""Reusable fakes for Discord objects.

The fakes implement only the small slice of the Discord API surface that the
cogs touch, which keeps the test suite free of any gateway connection or
network traffic.
"""

from __future__ import annotations

from types import SimpleNamespace

import discord


class FakeMessage:
    """Stand-in for ``discord.Message``."""

    def __init__(self, channel=None):
        self.channel = channel
        self.edits: list[dict] = []
        self.deleted = False
        self.sent: list[dict] = []

    async def edit(self, **kwargs):
        self.edits.append(kwargs)
        return self

    async def delete(self):
        self.deleted = True

    async def send(self, *args, **kwargs):
        message = FakeMessage(channel=self.channel)
        self.sent.append({"args": args, "kwargs": kwargs})
        return message


class FakeChannel(discord.abc.Messageable):
    """Minimal text channel (subclasses Messageable so isinstance checks pass)."""

    def __init__(self, channel_id=1000, name="deals"):
        self.id = channel_id
        self.name = name
        self.sent: list[dict] = []

    async def send(self, *args, **kwargs):
        message = FakeMessage(channel=self)
        self.sent.append({"args": args, "kwargs": kwargs})
        return message

    def permissions_for(self, member):
        return FakePermissions(send_messages=True)


class FakePermissions:
    """Permission container where every flag defaults to False."""

    def __init__(self, **enabled):
        for name, value in enabled.items():
            setattr(self, name, value)

    def __getattr__(self, name):
        return False


class FakeUser:
    """Stand-in for ``discord.User`` / ``discord.Member``."""

    def __init__(self, user_id=1, name="tester", **permissions):
        self.id = user_id
        self.name = name
        self.display_name = name
        self.mention = f"<@{user_id}>"
        self.bot = False
        self.guild_permissions = FakePermissions(**permissions)

    def __str__(self):
        return self.name


class FakeGuild:
    """Guild with a channel registry."""

    def __init__(self, guild_id=500, name="Test Guild", owner_id=999, channels=None):
        self.id = guild_id
        self.name = name
        self.owner_id = owner_id
        self.member_count = 7
        self.me = FakeUser(user_id=2, name="NekoBot")
        self._channels = {channel.id: channel for channel in (channels or [])}
        self.text_channels = list(self._channels.values())

    def get_channel(self, channel_id):
        return self._channels.get(channel_id)

    def permissions_for(self, member):
        return FakePermissions(send_messages=True)


class FakeTree:
    """Command tree stub."""

    def __init__(self, commands=None):
        self._commands = commands or []
        self.interaction_check = None
        self.on_error = None

    def get_commands(self):
        return list(self._commands)

    async def sync(self):
        return list(self._commands)


class FakeBot:
    """Bot stub exposing the attributes used by cogs and services."""

    def __init__(self, channels=None, guilds=None, latency=0.05, user=None):
        self._channels = {channel.id: channel for channel in (channels or [])}
        self.guilds = guilds or []
        self.latency = latency
        self.user = user or FakeUser(user_id=2, name="NekoBot")
        self.tree = FakeTree()
        self.added_cogs: list[object] = []
        self.loaded_extensions: list[str] = []
        self.presence = None

    def get_channel(self, channel_id):
        if channel_id is None:
            return None
        return self._channels.get(channel_id)

    async def fetch_channel(self, channel_id):
        channel = self.get_channel(channel_id)
        if channel is None:
            raise LookupError(channel_id)
        return channel

    async def fetch_user(self, user_id):
        return FakeUser(user_id=int(user_id), name=f"user{user_id}")

    async def add_cog(self, cog):
        self.added_cogs.append(cog)

    async def load_extension(self, extension):
        self.loaded_extensions.append(extension)

    async def change_presence(self, **kwargs):
        self.presence = kwargs


class FakeResponse:
    """Interaction response stub."""

    def __init__(self):
        self.done = False
        self.messages: list[dict] = []
        self.edits: list[dict] = []
        self.deferred = False

    def is_done(self):
        return self.done

    async def defer(self, **kwargs):
        self.deferred = True
        self.done = True

    async def send_message(self, *args, **kwargs):
        self.done = True
        self.messages.append({"args": args, "kwargs": kwargs})
        return FakeMessage()

    async def edit_message(self, *args, **kwargs):
        self.edits.append(kwargs)
        return FakeMessage()


class FakeFollowup:
    """Followup channel stub."""

    def __init__(self):
        self.messages: list[dict] = []

    async def send(self, *args, **kwargs):
        self.messages.append({"args": args, "kwargs": kwargs})
        return FakeMessage()

    @property
    def last_embed(self):
        for message in reversed(self.messages):
            if message["kwargs"].get("embed") is not None:
                return message["kwargs"]["embed"]
        return None


class FakeInteraction:
    """Interaction stub with response, followup and client wiring."""

    def __init__(
        self,
        user=None,
        guild=None,
        channel=None,
        client=None,
        command_name="test",
        channel_id=None,
    ):
        self.user = user or FakeUser()
        self.guild = guild
        self.guild_id = guild.id if guild else None
        self.channel = channel or FakeChannel()
        self.channel_id = channel_id if channel_id is not None else self.channel.id
        self.client = client or FakeBot(channels=[self.channel])
        self.command = SimpleNamespace(name=command_name, qualified_name=command_name)
        self.response = FakeResponse()
        self.followup = FakeFollowup()
        self.original_responses: list[dict] = []

    async def edit_original_response(self, **kwargs):
        self.original_responses.append(kwargs)
        return FakeMessage()

    async def original_response(self):
        return FakeMessage()


def async_getter(value):
    """Async stand-in for ``deal_cache.aget``, returning a fixed value."""

    async def _get(key):
        return value

    return _get


def async_setter(store):
    """Async stand-in for ``deal_cache.aset``, recording writes in ``store``."""

    async def _set(key, data):
        store[key] = data

    return _set


async def call_command(command, cog, interaction, *args, **kwargs):
    """Invoke a ``discord.app_commands.Command`` callback directly."""
    return await command.callback(cog, interaction, *args, **kwargs)


def make_deal(title="Game", store="Steam", price="$9.99", discount_percent=50, **overrides):
    """Build a deal dict shaped like the ones produced by the store clients."""
    deal = {
        "title": title,
        "store": store,
        "price": price,
        "discount_percent": discount_percent,
        "thumbnail": "https://example.com/thumb.jpg",
        "genres": "Action",
        "duration": "Tidak ada info",
        "store_icon": "🎯",
        "store_color": [0, 170, 255],
    }
    deal.update(overrides)
    return deal


def sample_deals(count=12, store_cycle=("Steam", "Epic Games", "GOG")):
    """Build ``count`` distinct deals cycling through stores."""
    deals = []
    for index in range(count):
        store = store_cycle[index % len(store_cycle)]
        deals.append(
            make_deal(
                title=f"Game {index}",
                store=store,
                price=f"${(index + 1) * 2}.99",
                discount_percent=50 + (index % 5) * 10,
            )
        )
    return deals
