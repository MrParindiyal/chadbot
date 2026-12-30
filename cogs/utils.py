from __future__ import annotations
import asyncio
import discord
from discord import app_commands
from discord.ext import commands
import logging
from src.__metadata__ import *
from src.config import EMOJIS, IGNORE_DOMAINS
from src.gemini import *
from src.media_utils import (
    bg_extractor,
    bg_extractor_insta_post,
    fetch_with_fallback,
)
from src.utils import create_media_embed, CancelButtonUi, SimpleLinkUi
import tldextract
from typing import TYPE_CHECKING
from urlextract import URLExtract

logger = logging.getLogger(__name__)


if TYPE_CHECKING:
    from main import CustomBot


class Utility(commands.Cog):
    def __init__(self, bot: CustomBot):
        self.bot = bot

    @app_commands.command(name="ping", description="Returns the bot's gateway latency")
    async def ping(self, interaction: discord.Interaction):
        latency_ms = round(self.bot.latency * 1000, 2)
        await interaction.response.send_message(f"pong! ({latency_ms} ms)")

    @app_commands.command(
        name="version", description="Bot's version and What's New? info"
    )
    async def version(self, interaction: discord.Interaction):
        await interaction.response.send_message(f"""
            This instance of bot is running `v{VERSION_INFO}` !\n{WHATS_NEW}
            """)

    @app_commands.command(name="info", description="Get some info and stats")
    async def info(self, interaction: discord.Interaction):
        latency_ms = round(self.bot.latency * 1000, 2)
        guild = interaction.guild
        await interaction.response.send_message(
            f"- Latency : {latency_ms} ms [Latency between a HEARTBEAT and a HEARTBEAT_ACK]\n"
            f"- Version : {VERSION_INFO}\n"
            f"- Max_upload : {interaction.filesize_limit / (1024*1024)} MB ({interaction.filesize_limit} B)\n"
            f"- Server_members : {guild.member_count if guild else "Only you buddy!"}"
        )

    @app_commands.command(name="ask", description="Ask questions to the AI underlords")
    @app_commands.describe(text="Type your question here")
    async def ask(self, interaction: discord.Interaction, text: str):
        if len(text) > 1024:
            await interaction.response.send_message(
                "Your question must be under 1000 characters.",
                ephemeral=True,
                delete_after=10,
            )
            return
        logger.info(
            f"User: {interaction.user} ID: {interaction.user.id} issued /ask with query: '{text}'"
        )
        await interaction.response.defer(thinking=True)
        response = await asyncio.to_thread(generative_response, str(text))
        await interaction.edit_original_response(content=response)

    @app_commands.command(
        name="search", description="Smart search with up-to-date info, LLM powered"
    )
    @app_commands.describe(text="Type your query here")
    async def search(self, interaction: discord.Interaction, text: str):
        if len(text) > 1024:
            await interaction.response.send_message(
                "Your question must be under 1000 characters.",
                ephemeral=True,
                delete_after=10,
            )
            return

        logger.info(
            f"User: {interaction.user} ID: {interaction.user.id} issued /search with query: '{text}'"
        )
        await interaction.response.defer(thinking=True)
        response = await asyncio.to_thread(generative_search, str(text))
        await interaction.edit_original_response(content=response)

    @app_commands.command(name="insta", description="Share reels from Instagram")
    @app_commands.describe(link="Reel link to share", spoiler="Mark media as spoiler?")
    async def insta(
        self, interaction: discord.Interaction, link: str, spoiler: bool = False
    ):
        await interaction.response.send_message(content=f":white_check_mark: Queued!")

        asyncio.create_task(bg_extractor(interaction, link, spoiler))

    @app_commands.command(name="insta_post", description="Share posts from Instagram")
    @app_commands.describe(link="Post link to share", spoiler="Mark media as spoiler?")
    async def insta_post(
        self, interaction: discord.Interaction, link: str, spoiler: bool = False
    ):
        await interaction.response.send_message(content=f":white_check_mark: Queued!")

        asyncio.create_task(bg_extractor_insta_post(interaction, link, spoiler))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.content and not message.author.bot and not message.attachments:
            message_content = message.content.strip()
            extractor = URLExtract(
                extract_email=False, cache_dns=False, extract_localhost=False
            )
            try:
                links = extractor.find_urls(message_content, only_unique=True)
            except:
                logger.warning(f"URLextractor failed...")
                return
            if len(links) != 1:
                return

            url = links[0]
            mark_as_spoiler = False
            keep = False

            urldata = tldextract.extract(url)
            if urldata.domain in IGNORE_DOMAINS:
                return

            message_content = message_content.replace(url, "")

            if "NODL" in message_content:
                return

            if "KEEP" in message_content:
                message_content = message_content.replace("KEEP", "")
                keep = True

            if "SPOILER" in message_content:
                message_content = message_content.replace("SPOILER", "")
                mark_as_spoiler = True

            author = message.author
            stop_event = asyncio.Event()
            cancel_view = CancelButtonUi(author.id, stop_event, url)

            content = f"{EMOJIS["loading"]} Attempting to download this..."
            guild = message.guild
            channel = message.channel
            updated_embed = create_media_embed(author, content, None)

            try:
                ack = await message.reply(
                    mention_author=True,
                    silent=True,
                    embed=updated_embed,
                    view=cancel_view,
                )
            except discord.errors.Forbidden as e:
                logger.warning(
                    f"{str(e)} ({guild if guild else "DM"} #{channel if channel else "Unknown"})"
                )
                return

            except discord.errors.HTTPException as e:
                if e.code == 50035:
                    logger.warning(
                        f"{e.code}: {str(e.text)} ({guild if guild else "DM"} #{channel if channel else "Unknown"})"
                    )
                return

            async def notify_compression():
                if stop_event.is_set():
                    return
                content_compression = f"{EMOJIS["catJam"]} File too big, compressing... {EMOJIS["loading"]}"
                updated_embed = create_media_embed(author, content_compression, None)
                await ack.edit(embed=updated_embed, view=cancel_view)

            async def notify_retry():
                if stop_event.is_set():
                    return
                content_retry = f"{EMOJIS["loading"]} Retrying with gallery-dl..."
                updated_embed = create_media_embed(author, content_retry, None)
                await ack.edit(embed=updated_embed, view=cancel_view)

            output_files = []

            try:
                output_files = await fetch_with_fallback(
                    url=url,
                    uid=author.id,
                    req_id=message.id,
                    stop_event=stop_event,
                    on_compress_start=notify_compression,
                    on_retry=notify_retry,
                    timeout=120,
                )

                updated_embed = create_media_embed(
                    author, None, message_content.strip()
                )

                attach = [
                    discord.File(filepath, spoiler=mark_as_spoiler)
                    for filepath, _ in output_files
                ]

                await ack.edit(
                    attachments=attach[:10],
                    embed=updated_embed,
                    view=SimpleLinkUi(url),
                )
                if not keep:
                    await message.delete()

            except asyncio.CancelledError:
                logger.warning(
                    f"Task aborted! By @{author.display_name} in {guild if guild else "DM"} #{channel if channel else "Unknown"}"
                )
                await ack.delete(delay=15)

            except asyncio.TimeoutError:
                logger.warning(
                    f"Compressor timed out! {url} by @{author.display_name} in {guild if guild else "DM"} #{channel if channel else "Unknown"}"
                )
                await ack.edit(
                    embed=create_media_embed(author, ":x: Operation timed out", None),
                    view=SimpleLinkUi(url),
                    delete_after=15,
                )

            except RuntimeError as e:
                logger.info(
                    f"Both yt-dlp and gallery-dl failed for {url} in {guild if guild else "DM"} #{channel if channel else "Unknown"}"
                )
                await ack.delete()

            except discord.Forbidden:
                await ack.edit(content=f"Missing permissions to delete message.")

            except discord.NotFound:
                await ack.edit(content=f"Original URL message not found!")

            except discord.HTTPException as e:
                logger.warning(f"{e.status}:{e.text}")
                await ack.edit(
                    content=f":x:Error >> HTTP{e.status} : {e.text}",
                    embed=None,
                    view=SimpleLinkUi(url),
                    delete_after=15,
                )
            except Exception as e:
                logger.exception(f"Failed to send the file. >> {e}")
                await ack.edit(
                    content=f":x: Something went wrong\n{str(e)[:100]}",
                    embed=None,
                    view=SimpleLinkUi(url),
                    delete_after=15,
                )

            finally:
                logger.debug("Clearing the download directory of the request")
                for ftuple in output_files:
                    for path in ftuple:
                        try:
                            os.remove(path)
                        except FileNotFoundError:
                            pass

        return


async def setup(bot: CustomBot):
    await bot.add_cog(Utility(bot))
