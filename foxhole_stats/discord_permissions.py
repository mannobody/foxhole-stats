"""Проверить права Discord-бота на сервере и в текстовом канале."""

import argparse
import asyncio
import sys
from getpass import getpass

import aiohttp
import discord

from .integrations.discord import CHANNEL_ID


def print_permissions(permissions):
    for enabled, label in ((True, "Разрешены"), (False, "Отключены")):
        names = [name for name, value in permissions if value == enabled]
        print(f"  {label}: {', '.join(names) or '—'}")


async def report(client, channel_id):
    print(f"Бот: {client.user} (ID {client.user.id})")
    try:
        channel = await client.fetch_channel(channel_id)
    except (discord.Forbidden, discord.NotFound) as exc:
        print(f"Discord не открыл канал {channel_id} (код {exc.code}). "
              "Права в этом канале определить невозможно.")
        servers = [server async for server in client.fetch_guilds(limit=None, with_counts=False)]
        print(f"Серверов у бота: {len(servers)}")
        channel = None
    else:
        if not isinstance(channel, discord.TextChannel):
            print(f"Канал {channel_id} имеет тип {channel.type}. Сборщику нужен текстовый канал.")
            return 1
        servers = [channel.guild]

    for server in servers:
        print(f"Сервер: {server.name or server.id} (ID {server.id})" if channel is None
              else f"ID сервера: {server.id}")
        try:
            guild = await client.fetch_guild(server.id, with_counts=False)
            member = await guild.fetch_member(client.user.id)
            print(f"Роли в «{guild.name}»: {', '.join(role.name for role in member.roles)}")
            print("Права на сервере")
            print_permissions(member.guild_permissions)
            if channel is not None:
                # Bind the channel to the guild with populated roles for overwrite resolution.
                target = await guild.fetch_channel(channel_id)
                permissions = target.permissions_for(member)
                print(f"Права в канале #{target.name} (ID {channel_id})")
                print_permissions(permissions)
                print("Просматривать канал:", "да" if permissions.view_channel else "нет")
                print("Читать историю сообщений:", "да" if permissions.read_message_history else "нет")
                return int(not (permissions.view_channel and permissions.read_message_history))
        except discord.HTTPException as exc:
            print(f"Не удалось получить сведения о правах (HTTP {exc.status}, код {exc.code}).")
    return 1


async def run(channel_id):
    async with discord.Client(intents=discord.Intents.none()) as client:
        await client.login(getpass("Токен Discord-бота > ").strip())
        return await report(client, channel_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", type=int, default=CHANNEL_ID, help="ID текстового канала")
    args = parser.parse_args()
    try:
        return asyncio.run(run(args.channel))
    except discord.LoginFailure:
        print("Discord отклонил токен бота.", file=sys.stderr)
    except discord.HTTPException as exc:
        print(f"Ошибка Discord (HTTP {exc.status}, код {exc.code}).", file=sys.stderr)
    except (aiohttp.ClientError, OSError) as exc:
        print(f"Ошибка соединения: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
