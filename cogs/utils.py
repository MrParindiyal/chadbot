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
    download_and_compress,
    bg_extractor_insta_post,
    download_and_compress_insta_posts,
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
                content_compression = f"{EMOJIS["catJam"]} File too big, compressing... {EMOJIS["loading"]}"
                updated_embed = create_media_embed(author, content_compression, None)
                await ack.edit(embed=updated_embed, view=cancel_view)

            raw_file, final_file = None, None

            try:
                final_file, raw_file = await download_and_compress(
                    url=url,
                    uid=author.id,
                    req_id=message.id,
                    stop_event=stop_event,
                    on_compress_start=notify_compression,
                    timeout=180,
                )

                updated_embed = create_media_embed(
                    author, None, message_content.strip()
                )
                await ack.edit(
                    attachments=[discord.File(final_file, spoiler=mark_as_spoiler)],
                    embed=updated_embed,
                    view=SimpleLinkUi(url),
                )
                if not keep:
                    await message.delete()

            except RuntimeError:
                logger.info(f"yt-dlp failed, falling back to gallery-dl")
                logger.debug(f"Editing response status")

                updated_content = f"{EMOJIS["loading"]} Retrying with gallery-dl..."
                updated_embed = create_media_embed(author, updated_content, None)
                await ack.edit(embed=updated_embed, view=cancel_view)

                logger.debug(f"Calling gallery-dl version")
                try:
                    output_files = await download_and_compress_insta_posts(
                        url=url,
                        uid=author.id,
                        req_id=message.id,
                        stop_event=stop_event,
                        on_compress_start=notify_compression,
                        timeout=200,
                    )
                except RuntimeError as e:
                    raw_err = str(e)
                    logger.warning(f"gallery-dl failed for {url}: {raw_err}")
                    await ack.delete()
                    return
                logger.debug("Preparing attachments for discord embed")
                attach = [
                    discord.File(final_file, spoiler=mark_as_spoiler)
                    for final_file, _ in output_files
                ]

                updated_embed = create_media_embed(
                    author, None, message_content.strip()
                )
                await ack.edit(
                    attachments=attach, embed=updated_embed, view=SimpleLinkUi(url)
                )

                if not keep:
                    await message.delete()

                logger.debug("Clearing the download directory of the request")
                if output_files:
                    for ftuple in output_files:
                        for fpath in ftuple:
                            try:
                                os.remove(fpath)
                            except FileNotFoundError:
                                pass

            except asyncio.CancelledError:
                logger.warning(
                    f"Task aborted! By @{author.display_name} in {guild if guild else "DM"} #{channel if channel else "Unknown"}"
                )
                await ack.edit(delete_after=15)
            except asyncio.TimeoutError:
                logger.warning(
                    f"Compressor timed out! {url} by @{author.display_name} in {guild if guild else "DM"} #{channel if channel else "Unknown"}"
                )
                await ack.edit(
                    embed=create_media_embed(author, ":x: Operation timed out", None),
                    view=SimpleLinkUi(url),
                    delete_after=15,
                )
            except RuntimeError:
                await ack.delete()
            except discord.Forbidden:
                await ack.edit(content=f"Missing permissions to delete message.")
            except discord.NotFound:
                await ack.edit(content=f"Original URL message not found!")
            except Exception as e:
                logger.exception(f"Failed to send the file.")
                await ack.edit(
                    content=f":x: Something went wrong :( {str(e)[:75]}",
                    delete_after=15,
                )
            finally:
                logger.debug("Clearing the download directory of the request")
                for path in {raw_file, final_file}:
                    if path and os.path.exists(path):
                        try:
                            os.remove(path)
                        except FileNotFoundError:
                            pass

        return


async def setup(bot: CustomBot):
    await bot.add_cog(Utility(bot))
