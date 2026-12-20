from __future__ import annotations

import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock


def _ensure_discord_stub() -> None:
    """Stub minimal discord.py symbols if discord is not installed in the test environment."""
    try:
        import discord  # noqa: F401
        return
    except ModuleNotFoundError:
        pass

    def _identity_decorator(*args: object, **kwargs: object):
        def _wrap(fn):
            return fn
        return _wrap

    discord_mod = types.ModuleType("discord")
    app_commands_mod = types.ModuleType("discord.app_commands")
    app_commands_mod.command = _identity_decorator  # type: ignore[attr-defined]
    app_commands_mod.describe = _identity_decorator  # type: ignore[attr-defined]
    app_commands_mod.guild_only = _identity_decorator  # type: ignore[attr-defined]
    app_commands_mod.default_permissions = _identity_decorator  # type: ignore[attr-defined]

    ext_mod = types.ModuleType("discord.ext")
    commands_mod = types.ModuleType("discord.ext.commands")

    class _Cog:
        @staticmethod
        def listener(*args: object, **kwargs: object):
            return _identity_decorator()

    commands_mod.Cog = _Cog  # type: ignore[attr-defined]
    ext_mod.commands = commands_mod  # type: ignore[attr-defined]
    discord_mod.app_commands = app_commands_mod  # type: ignore[attr-defined]
    discord_mod.ext = ext_mod  # type: ignore[attr-defined]

    sys.modules["discord"] = discord_mod
    sys.modules["discord.app_commands"] = app_commands_mod
    sys.modules["discord.ext"] = ext_mod
    sys.modules["discord.ext.commands"] = commands_mod


_ensure_discord_stub()

import discord  # noqa: E402


def _ensure_discord_runtime_attrs() -> None:
    """Ensure stubbed discord module has Embed/Member/exceptions needed by async tests."""
    if hasattr(discord, "Embed"):
        return

    class _Embed:
        def __init__(self, *, title: str | None = None, description: str | None = None, color: int | None = None, timestamp: object = None) -> None:
            self.title = title
            self.description = description or ""
            self.color = color
            self.timestamp = timestamp
            self.footer = SimpleNamespace(text=None)

        def set_footer(self, *, text: str) -> None:
            self.footer = SimpleNamespace(text=text)

    class _HTTPException(Exception):
        pass

    class _Forbidden(_HTTPException):
        pass

    class _Member:
        pass

    class _TextChannel:
        pass

    class _Role:
        pass

    class _PermissionOverwrite:
        def __init__(self, **kwargs: bool | None) -> None:
            self.view_channel: bool | None = kwargs.get("view_channel")
            self.send_messages: bool | None = kwargs.get("send_messages")
            self.send_messages_in_threads: bool | None = kwargs.get("send_messages_in_threads")
            self.create_public_threads: bool | None = kwargs.get("create_public_threads")
            self.create_private_threads: bool | None = kwargs.get("create_private_threads")

        def is_empty(self) -> bool:
            return all(v is None for v in self.__dict__.values())

    discord.Embed = _Embed  # type: ignore[attr-defined]
    discord.HTTPException = _HTTPException  # type: ignore[attr-defined]
    discord.Forbidden = _Forbidden  # type: ignore[attr-defined]
    discord.Member = _Member  # type: ignore[attr-defined]
    discord.TextChannel = _TextChannel  # type: ignore[attr-defined]
    discord.Role = _Role  # type: ignore[attr-defined]
    discord.PermissionOverwrite = _PermissionOverwrite  # type: ignore[attr-defined]


_ensure_discord_runtime_attrs()

from kira.cogs.moderation import Moderation, deduplicate_members  # noqa: E402


class _FakeMember(discord.Member):  # type: ignore[misc]
    """Test double compatible with both real discord.Member and the fallback stub."""

    def __init__(
        self,
        member_id: int,
        *,
        name: str | None = None,
        top_role: int = 10,
        bot: bool = False,
        admin: bool = False,
    ) -> None:
        self._id = member_id
        self._name = name or f"user{member_id}"
        self._mention = f"<@{member_id}>"
        self._top_role = top_role
        self._bot = bot
        self._roles: list[object] = []
        self._guild_permissions = SimpleNamespace(
            administrator=admin,
            moderate_members=admin,
            kick_members=admin,
            ban_members=admin,
        )
        self.send = AsyncMock()
        self.kick = AsyncMock()
        self.ban = AsyncMock()

    @property
    def id(self) -> int:
        return self._id

    @property
    def name(self) -> str:
        return self._name

    @property
    def mention(self) -> str:
        return self._mention

    @property
    def top_role(self) -> int:
        return self._top_role

    @property
    def bot(self) -> bool:
        return self._bot

    @property
    def roles(self) -> list[object]:
        return self._roles

    @property
    def guild_permissions(self) -> SimpleNamespace:
        return self._guild_permissions

    def __str__(self) -> str:
        return self._name


def _make_member(
    member_id: int,
    *,
    name: str | None = None,
    top_role: int = 10,
    bot: bool = False,
    admin: bool = False,
) -> object:
    return _FakeMember(
        member_id,
        name=name,
        top_role=top_role,
        bot=bot,
        admin=admin,
    )


def _make_interaction(guild: object, moderator: object) -> object:
    return SimpleNamespace(
        guild=guild,
        user=moderator,
        response=SimpleNamespace(
            send_message=AsyncMock(),
            defer=AsyncMock(),
        ),
        followup=SimpleNamespace(
            send=AsyncMock(),
        ),
    )


async def _invoke_app_command(
    cog: Moderation, cmd: object, *args: object, **kwargs: object
) -> None:
    """Invoke a slash command whether wrapped by real discord.py or stubbed."""
    callback = getattr(cmd, "callback", None)
    if callback is not None:
        await callback(cog, *args, **kwargs)
    else:
        await cmd(*args, **kwargs)  # type: ignore[operator]


class TestDeduplicateMembers(unittest.TestCase):
    def test_removes_none_and_duplicates_preserving_order(self) -> None:
        m1 = SimpleNamespace(id=1)
        m2 = SimpleNamespace(id=2)
        m1_dup = SimpleNamespace(id=1)
        m3 = SimpleNamespace(id=3)

        result = deduplicate_members([m1, None, m2, m1_dup, m3, None])  # type: ignore[list-item]
        self.assertEqual([m.id for m in result], [1, 2, 3])
        self.assertIs(result[0], m1)

    def test_single_member(self) -> None:
        m1 = SimpleNamespace(id=42)
        result = deduplicate_members([m1, None, None, None, None])  # type: ignore[list-item]
        self.assertEqual([m.id for m in result], [42])


class TestCheckHierarchy(unittest.TestCase):
    def setUp(self) -> None:
        self.cog = Moderation(bot=None)  # type: ignore[arg-type]
        self.bot_member = SimpleNamespace(id=999, top_role=50)
        self.guild = SimpleNamespace(owner_id=100, me=self.bot_member)

    def test_rejects_self(self) -> None:
        mod = SimpleNamespace(id=10, top_role=30)
        err = self.cog._check_hierarchy(self.guild, mod, mod)  # type: ignore[arg-type]
        self.assertIsNotNone(err)

    def test_rejects_bot_itself(self) -> None:
        mod = SimpleNamespace(id=10, top_role=60)
        err = self.cog._check_hierarchy(self.guild, mod, self.bot_member)  # type: ignore[arg-type]
        self.assertIsNotNone(err)

    def test_rejects_guild_owner(self) -> None:
        mod = SimpleNamespace(id=10, top_role=60)
        owner = SimpleNamespace(id=100, top_role=10)
        err = self.cog._check_hierarchy(self.guild, mod, owner)  # type: ignore[arg-type]
        self.assertIsNotNone(err)

    def test_rejects_equal_or_higher_role_than_moderator(self) -> None:
        mod = SimpleNamespace(id=10, top_role=30)
        target = SimpleNamespace(id=20, top_role=30)
        err = self.cog._check_hierarchy(self.guild, mod, target)  # type: ignore[arg-type]
        self.assertIsNotNone(err)

    def test_rejects_higher_role_than_bot(self) -> None:
        owner_mod = SimpleNamespace(id=100, top_role=90)
        target = SimpleNamespace(id=20, top_role=55)
        err = self.cog._check_hierarchy(self.guild, owner_mod, target)  # type: ignore[arg-type]
        self.assertIsNotNone(err)

    def test_allows_valid_target(self) -> None:
        mod = SimpleNamespace(id=10, top_role=40)
        target = SimpleNamespace(id=20, top_role=10)
        err = self.cog._check_hierarchy(self.guild, mod, target)  # type: ignore[arg-type]
        self.assertIsNone(err)


class TestMultiTargetCommands(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.bot_member = _make_member(999, name="KiraBot", top_role=80, bot=True)
        self.mod = _make_member(10, name="Mod", top_role=60, admin=True)
        self.guild = SimpleNamespace(
            id=1,
            name="TestGuild",
            owner_id=100,
            me=self.bot_member,
            get_channel=lambda _cid: None,
        )
        self.db = SimpleNamespace(
            get_staff_roles=AsyncMock(return_value=[]),
            get_guild_config=AsyncMock(return_value={"canal_logs": None, "canal_punicoes": None, "warn_escalation_enabled": 0}),
            add_warn=AsyncMock(side_effect=[(1, 1), (2, 1)]),
        )
        self.cog = Moderation(bot=SimpleNamespace(db=self.db))  # type: ignore[arg-type]

    async def test_warn_multi_target_deduplicates_and_handles_partial_failure(self) -> None:
        u1 = _make_member(201, top_role=10)
        u2 = _make_member(202, top_role=10)
        bot_target = _make_member(203, top_role=10, bot=True)
        high_role = _make_member(204, top_role=70)
        interaction = _make_interaction(self.guild, self.mod)

        await _invoke_app_command(
            self.cog,
            self.cog.warn,
            interaction,
            membro=u1,
            motivo="spam",
            membro_2=u2,
            membro_3=u1,  # duplicate
            membro_4=bot_target,
            membro_5=high_role,
        )

        self.assertEqual(self.db.add_warn.await_count, 2)
        u1.send.assert_awaited_once()  # type: ignore[attr-defined]
        u2.send.assert_awaited_once()  # type: ignore[attr-defined]
        interaction.followup.send.assert_awaited_once()  # type: ignore[attr-defined]
        embed = interaction.followup.send.await_args.kwargs["embed"]  # type: ignore[attr-defined]
        self.assertEqual(embed.title, "advertências registradas")
        self.assertIn("aplicado (2)", embed.description)
        self.assertIn("não aplicado (2)", embed.description)

    async def test_kick_multi_target_partial_failure(self) -> None:
        u1 = _make_member(301, top_role=10)
        high_role = _make_member(302, top_role=70)
        interaction = _make_interaction(self.guild, self.mod)

        await _invoke_app_command(
            self.cog,
            self.cog.kick,
            interaction,
            membro=u1,
            motivo="raid",
            membro_2=high_role,
        )

        u1.kick.assert_awaited_once()  # type: ignore[attr-defined]
        high_role.kick.assert_not_awaited()  # type: ignore[attr-defined]
        embed = interaction.followup.send.await_args.kwargs["embed"]  # type: ignore[attr-defined]
        self.assertEqual(embed.title, "membros expulsos")
        self.assertIn("expulsos (1)", embed.description)
        self.assertIn("não aplicado (1)", embed.description)

    async def test_ban_multi_target_handles_forbidden_and_delete_days(self) -> None:
        u1 = _make_member(401, top_role=10)
        u2 = _make_member(402, top_role=10)
        u2.ban.side_effect = discord.Forbidden.__new__(discord.Forbidden)  # type: ignore[attr-defined]
        interaction = _make_interaction(self.guild, self.mod)

        await _invoke_app_command(
            self.cog,
            self.cog.ban,
            interaction,
            membro=u1,
            motivo="scam",
            deletar_mensagens_dias=2,
            membro_2=u2,
        )

        u1.ban.assert_awaited_once_with(reason="Mod: scam", delete_message_seconds=2 * 86400)  # type: ignore[attr-defined]
        u2.ban.assert_awaited_once()  # type: ignore[attr-defined]
        embed = interaction.followup.send.await_args.kwargs["embed"]  # type: ignore[attr-defined]
        self.assertEqual(embed.title, "membros banidos")
        self.assertIn("banidos (1)", embed.description)
        self.assertIn("não aplicado (1)", embed.description)


class _FakeRole(discord.Role):  # type: ignore[misc]
    def __init__(self, role_id: int, name: str, *, default: bool = False) -> None:
        self._id = role_id
        self._name = name
        self._default = default

    @property
    def id(self) -> int:
        return self._id

    @property
    def name(self) -> str:
        return self._name

    def is_default(self) -> bool:
        return self._default

    def __hash__(self) -> int:
        return hash(("role", self._id))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _FakeRole) and self._id == other._id


class _FakeLockChannel(discord.TextChannel):  # type: ignore[misc]
    def __init__(
        self,
        channel_id: int,
        overwrites: dict[object, discord.PermissionOverwrite],
        *,
        fail_on_target_id: int | None = None,
    ) -> None:
        self._id = channel_id
        self._overwrites: dict[object, discord.PermissionOverwrite] = dict(overwrites)
        self._fail_on_target_id = fail_on_target_id
        self.send = AsyncMock()

    @property
    def id(self) -> int:
        return self._id

    @property
    def mention(self) -> str:
        return f"<#{self._id}>"

    @property
    def overwrites(self) -> dict[object, discord.PermissionOverwrite]:
        return dict(self._overwrites)

    def overwrites_for(self, obj: object) -> discord.PermissionOverwrite:
        existing = self._overwrites.get(obj)
        if existing is None:
            return discord.PermissionOverwrite()
        return discord.PermissionOverwrite(
            view_channel=existing.view_channel,
            send_messages=existing.send_messages,
            send_messages_in_threads=existing.send_messages_in_threads,
            create_public_threads=existing.create_public_threads,
            create_private_threads=existing.create_private_threads,
        )

    async def set_permissions(
        self,
        target: object,
        *,
        overwrite: discord.PermissionOverwrite | None = None,
        reason: str | None = None,
    ) -> None:
        target_id = getattr(target, "id", None)
        if self._fail_on_target_id is not None and target_id == self._fail_on_target_id:
            raise discord.Forbidden.__new__(discord.Forbidden)
        if overwrite is None:
            self._overwrites.pop(target, None)
        else:
            self._overwrites[target] = overwrite


class TestLockUnlockCommands(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.everyone = _FakeRole(1, "@everyone", default=True)
        self.trombadinha = _FakeRole(20, "Trombadinhas")
        self.valentao = _FakeRole(21, "Valentões")
        self.staff_role = _FakeRole(30, "Staff")
        self.roles_by_id = {
            self.everyone.id: self.everyone,
            self.trombadinha.id: self.trombadinha,
            self.valentao.id: self.valentao,
            self.staff_role.id: self.staff_role,
        }

        self.bot_member = _make_member(999, name="KiraBot", top_role=80, bot=True, admin=True)
        self.mod = _make_member(10, name="Mod", top_role=60, admin=True)
        self.members_by_id = {self.bot_member.id: self.bot_member, self.mod.id: self.mod}

        self.guild = SimpleNamespace(
            id=1,
            name="TestGuild",
            owner_id=100,
            me=self.bot_member,
            default_role=self.everyone,
            get_role=lambda rid: self.roles_by_id.get(rid),
            get_member=lambda mid: self.members_by_id.get(mid),
            get_channel=lambda _cid: None,
        )

        self.locks: dict[int, dict[str, object]] = {}

        async def _get_lock(channel_id: int) -> dict[str, object] | None:
            return self.locks.get(channel_id)

        async def _save_lock(
            channel_id: int,
            guild_id: int,
            locked_by: int,
            reason: str,
            overwrites: list[dict[str, object]],
        ) -> None:
            self.locks[channel_id] = {
                "channel_id": channel_id,
                "guild_id": guild_id,
                "locked_by": locked_by,
                "reason": reason,
                "overwrites": overwrites,
            }

        async def _delete_lock(channel_id: int) -> bool:
            return self.locks.pop(channel_id, None) is not None

        self.db = SimpleNamespace(
            get_staff_roles=AsyncMock(return_value=[self.staff_role.id]),
            get_guild_config=AsyncMock(return_value={"canal_logs": None}),
            get_channel_lock=AsyncMock(side_effect=_get_lock),
            save_channel_lock=AsyncMock(side_effect=_save_lock),
            delete_channel_lock=AsyncMock(side_effect=_delete_lock),
        )
        self.cog = Moderation(bot=SimpleNamespace(db=self.db))  # type: ignore[arg-type]

    async def test_lock_and_unlock_with_everyone_already_denied_and_trombadinha_allowed(
        self,
    ) -> None:
        channel = _FakeLockChannel(
            500,
            {
                self.everyone: discord.PermissionOverwrite(
                    view_channel=False, send_messages=False
                ),
                self.trombadinha: discord.PermissionOverwrite(
                    view_channel=True, send_messages=True
                ),
                self.valentao: discord.PermissionOverwrite(view_channel=True),
            },
        )
        interaction = _make_interaction(self.guild, self.mod)
        interaction.channel = channel

        await _invoke_app_command(self.cog, self.cog.lock, interaction, motivo="manutenção")

        # Everyone & Trombadinhas denied on all 4 locked perms, view_channel preserved
        ev_ow = channel.overwrites_for(self.everyone)
        self.assertFalse(ev_ow.view_channel)
        self.assertFalse(ev_ow.send_messages)
        self.assertFalse(ev_ow.send_messages_in_threads)
        self.assertFalse(ev_ow.create_public_threads)
        self.assertFalse(ev_ow.create_private_threads)

        tr_ow = channel.overwrites_for(self.trombadinha)
        self.assertTrue(tr_ow.view_channel)
        self.assertFalse(tr_ow.send_messages)
        self.assertFalse(tr_ow.send_messages_in_threads)
        self.assertFalse(tr_ow.create_public_threads)
        self.assertFalse(tr_ow.create_private_threads)

        # Valentões had no allowed send perms, so it stayed untouched
        val_ow = channel.overwrites_for(self.valentao)
        self.assertTrue(val_ow.view_channel)
        self.assertIsNone(val_ow.send_messages)

        # Staff role allowed on all 4 locked perms without touching view_channel
        st_ow = channel.overwrites_for(self.staff_role)
        self.assertIsNone(st_ow.view_channel)
        self.assertTrue(st_ow.send_messages)
        self.assertTrue(st_ow.send_messages_in_threads)
        self.assertTrue(st_ow.create_public_threads)
        self.assertTrue(st_ow.create_private_threads)

        # Double lock is rejected
        interaction2 = _make_interaction(self.guild, self.mod)
        interaction2.channel = channel
        await _invoke_app_command(self.cog, self.cog.lock, interaction2)
        embed2 = interaction2.followup.send.await_args.kwargs["embed"]
        self.assertIn("já está trancado", embed2.description)

        # Unlock restores exact pre-lock state and removes temporary staff overwrite
        interaction3 = _make_interaction(self.guild, self.mod)
        interaction3.channel = channel
        await _invoke_app_command(self.cog, self.cog.unlock, interaction3)

        ev_restored = channel.overwrites_for(self.everyone)
        self.assertFalse(ev_restored.view_channel)
        self.assertFalse(ev_restored.send_messages)
        self.assertIsNone(ev_restored.send_messages_in_threads)

        tr_restored = channel.overwrites_for(self.trombadinha)
        self.assertTrue(tr_restored.view_channel)
        self.assertTrue(tr_restored.send_messages)
        self.assertIsNone(tr_restored.send_messages_in_threads)

        self.assertNotIn(self.staff_role, channel.overwrites)
        self.assertNotIn(500, self.locks)

    async def test_unlock_rejects_channel_without_lock_record_and_never_resets_everyone(
        self,
    ) -> None:
        channel = _FakeLockChannel(
            501,
            {self.everyone: discord.PermissionOverwrite(view_channel=False, send_messages=False)},
        )
        interaction = _make_interaction(self.guild, self.mod)
        interaction.channel = channel

        await _invoke_app_command(self.cog, self.cog.unlock, interaction)

        embed = interaction.followup.send.await_args.kwargs["embed"]
        self.assertIn("não está trancado", embed.description)
        self.assertFalse(channel.overwrites_for(self.everyone).send_messages)

    async def test_lock_warns_when_no_staff_roles_configured(self) -> None:
        self.db.get_staff_roles = AsyncMock(return_value=[])
        channel = _FakeLockChannel(
            502,
            {self.trombadinha: discord.PermissionOverwrite(view_channel=True, send_messages=True)},
        )
        interaction = _make_interaction(self.guild, self.mod)
        interaction.channel = channel

        await _invoke_app_command(self.cog, self.cog.lock, interaction)

        embed = interaction.followup.send.await_args.kwargs["embed"]
        self.assertIn("trancado com sucesso", embed.description)
        self.assertIn("/add-staff", embed.description)

    async def test_lock_rolls_back_on_forbidden_midway(self) -> None:
        channel = _FakeLockChannel(
            503,
            {
                self.everyone: discord.PermissionOverwrite(view_channel=False, send_messages=False),
                self.trombadinha: discord.PermissionOverwrite(
                    view_channel=True, send_messages=True
                ),
            },
            fail_on_target_id=self.staff_role.id,
        )
        interaction = _make_interaction(self.guild, self.mod)
        interaction.channel = channel

        await _invoke_app_command(self.cog, self.cog.lock, interaction)

        # Rollback restored Trombadinhas and did not save lock record
        self.assertTrue(channel.overwrites_for(self.trombadinha).send_messages)
        self.assertIsNone(channel.overwrites_for(self.trombadinha).send_messages_in_threads)
        self.assertNotIn(503, self.locks)
        embed = interaction.followup.send.await_args.kwargs["embed"]
        self.assertIn("não tenho permissão", embed.description)


if __name__ == "__main__":
    unittest.main()
