from aiolimiter import AsyncLimiter
import asyncio, discord, glob
import json, logging, os
from src.config import EMOJIS, PROJECT_ROOT, DOWNLOADS_DIR
from src.utils import run_cmd_cancellable, CancelButtonUi, SimpleLinkUi
from typing import Callable, Awaitable
import urllib.parse
import yt_dlp
from yt_dlp.utils import DownloadError

logger = logging.getLogger(__name__)

ratelimiter = AsyncLimiter(5, 60)


def download_ig_media(
    url: str,
    uid: int,
    interactionid: int,
    stop_event: asyncio.Event | None,
    output_dir: str = str(DOWNLOADS_DIR / "raw"),
) -> dict:

    os.makedirs(output_dir, exist_ok=True)
    parsed_url = urllib.parse.urlparse(url)
    query_param = urllib.parse.parse_qs(parsed_url.query)
    target_index = query_param.get("img_index", ["1"])[0]

    def _cancel_hook(d):
        if stop_event and stop_event.is_set():
            raise DownloadError("ABORTED_BY_USER")

    ydl_opts = {
        "outtmpl": os.path.join(output_dir, f"{uid}_%(id).8s_{interactionid}.%(ext)s"),
        "format": "bv*+ba/b",  # best audio + video, or single best stream
        "merge_output_format": "mp4",  # merge separate streams into MP4 when possible.
        "ffmpeg_location": "/usr/local/bin/ffmpeg",  # path to ffmpeg bin
        "quiet": True,
        "no_warnings": True,
        "playlist_items": target_index,
        "extractor_args": {"generic": {"impersonate": ["chrome"]}},
        "progress_hooks": [_cancel_hook],
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)

            if info and "entries" in info:
                entries = [entry for entry in info["entries"] if entry != None]
                if entries == None:
                    return {
                        "success": False,
                        "error": f"Slide {target_index} could not be found or downloaded.",
                    }
                info = entries[0]

            # This gives you the actual requested output filename,
            # accounting for yt-dlp's post-processing.
            filename = ydl.prepare_filename(info)

            # If video+audio were merged, prepare_filename() can still
            # contain the original video extension, so check alternatives.
            base, _ = os.path.splitext(filename)

            possible_files = [
                filename,
                base + ".mp4",
                base + ".mkv",
                base + ".webm",
            ]

            final_filename = next(
                (path for path in possible_files if os.path.exists(path)), None
            )

            if not final_filename:
                return {
                    "success": False,
                    "error": "Download completed but output file could not be located.",
                }

            ext = os.path.splitext(final_filename)[1].lower().lstrip(".")

            media_type = "video" if ext in {"mp4", "mkv", "webm", "mov"} else ext

            return {
                "success": True,
                "file_path": final_filename,
                "media_type": media_type,
                "extension": ext,
            }

    except Exception as e:
        for part_file in glob.glob(
            os.path.join(output_dir, f"{uid}_*_{interactionid}*")
        ):
            try:
                os.remove(part_file)
            except OSError:
                pass
        if "ABORTED_BY_USER" in str(e):
            return {"success": False, "aborted": True, "error": "Aborted by user"}
        return {"success": False, "aborted": False, "error": str(e)}


async def compressor(
    input_file: str,
    target_size=19.6,
    output_file: str = str(DOWNLOADS_DIR / "compressed" / "out_compressed.mp4"),
    stop_event: asyncio.Event | None = None,
) -> str:
    async with ratelimiter:
        os.makedirs(os.path.dirname(os.path.abspath(output_file)), exist_ok=True)

        # turn off black formatter for this block
        # fmt: off
        probe_cmd = [
            "ffprobe",
            "-v", "error",
            "-show_entries",
            "format=duration:stream=width,height",
            "-select_streams", "v:0",
            "-of", "json",
            input_file,
        ]
        #fmt: on

        probe_output = await run_cmd_cancellable(
            probe_cmd, stop_event=stop_event, capture_stdout=True
        )
        probe_data = json.loads(probe_output.decode("utf-8"))

        video_info = probe_data["streams"][0]
        width = video_info["width"]
        height = video_info["height"]

        duration = float(probe_data["format"]["duration"])

        total_bits = (
            target_size * 1024 * 1024 * 8 * 0.96
        )  # container overhead margin ~4.5%
        total_bitrate = int(total_bits / duration)
        audio_bitrate = 64 if total_bitrate < 350_000 else 96
        video_bitrate = max(64_000, total_bitrate - (audio_bitrate * 1000))

        max_dim = max(width, height)
        scale_filter = ""

        # Downscale only when bitrate per pixel would produce severe compression artifacts
        if video_bitrate < 400_000 and max_dim > 720:
            scale_filter = "scale=w=720:h=720:force_original_aspect_ratio=decrease,"
        elif video_bitrate < 1_200_000 and max_dim > 1080:
            scale_filter = "scale=w=1080:h=1080:force_original_aspect_ratio=decrease,"

        v_filter = f"{scale_filter}pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p"

        passlog_prefix = os.path.splitext(os.path.abspath(output_file))[0] + "_2pass"

        # turn off black formatter for this block
        # fmt: off
        pass1_cmd = [
            "ffmpeg", "-y", "-i", input_file,
            "-c:v", "libx264",
            "-b:v", str(video_bitrate),
            "-maxrate", f"{int(video_bitrate * 1.2 // 1000)}k",
            "-bufsize", f"{int(video_bitrate * 1.2 // 1000)}k",
            "-preset", "veryfast",
            "-vf", v_filter,
            "-threads", "0",
            "-pass", "1",
            "-passlogfile", passlog_prefix,
            "-an", "-f",
            "null", os.devnull,
            "-v", "error",
            "-hide_banner", "-stats"
        ]

        pass2_cmd = [
            "ffmpeg", "-y", "-i", input_file,
            "-c:v", "libx264",
            "-b:v", str(video_bitrate),
            "-maxrate", f"{int(video_bitrate * 1.2 // 1000)}k",
            "-bufsize", f"{int(video_bitrate * 1.2 // 1000)}k",
            "-preset", "veryfast",
            "-vf", v_filter,
            "-threads", "0",
            "-pass", "2",
            "-passlogfile", passlog_prefix,
            "-c:a", "aac",
            "-b:a", f"{audio_bitrate}k",
            "-fs", f"{int(target_size * 1024*1024*0.96)}",
            "-v", "error",
            "-hide_banner", "-stats",
            output_file,
        ]
        #fmt: on
        try:
            await run_cmd_cancellable(pass1_cmd, stop_event=stop_event)
            await run_cmd_cancellable(pass2_cmd, stop_event=stop_event)

        except asyncio.CancelledError:
            # Remove half-written output file if cancelled during pass 2
            if os.path.exists(output_file):
                os.remove(output_file)
            raise

        finally:
            for ext in ["-0.log", "-0.log.mbtree", "-0.log.temp", "-0.log.mbtree.temp"]:
                log_file = f"{passlog_prefix}{ext}"
                if os.path.exists(log_file):
                    os.remove(log_file)

        return output_file


async def bg_extractor(interaction: discord.Interaction, url: str, mark_spoiler: bool):
    stop_event = asyncio.Event()
    cancel_view = CancelButtonUi(interaction.user.id, stop_event, url)
    guild = interaction.guild
    channel = interaction.channel

    await interaction.edit_original_response(
        content=f"{EMOJIS["loading"]} Downloading request...", view=cancel_view
    )

    async def notify_compression():
        await interaction.edit_original_response(
            content=f"{EMOJIS["catJam"]} File too big, compressing... {EMOJIS["loading"]}",
            view=cancel_view,
        )

    raw_file, final_file = None, None

    try:
        final_file, raw_file = await download_and_compress(
            url=url,
            uid=interaction.user.id,
            req_id=interaction.id,
            stop_event=stop_event,
            on_compress_start=notify_compression,
            timeout=200,
        )

        await interaction.edit_original_response(
            content=None,
            attachments=[discord.File(final_file, spoiler=mark_spoiler)],
            view=SimpleLinkUi(url),
        )

    except asyncio.CancelledError:
        logger.warning(
            f"Task aborted! By @{interaction.user.display_name} in {guild if guild else "DMs"} #{channel if channel else "Unknown"}"
        )

    except asyncio.TimeoutError:
        logger.warning(
            f"Compressor timed out! {url} by @{interaction.user.display_name} in {guild if guild else "DMs"} #{channel if channel else "Unknown"}"
        )
        await interaction.edit_original_response(
            content=f":x: Compressor timed out", view=SimpleLinkUi(url)
        )

    except RuntimeError as e:
        logger.warning(f"{e}")
        await interaction.edit_original_response(
            content=f":x: {e}", view=SimpleLinkUi(url)
        )

    except Exception as e:
        logger.exception(f"Failed to send the file. {str(e)[:150]}")
        await interaction.edit_original_response(
            content=f":x: Processing Failed\n{str(e)[:150]}", view=SimpleLinkUi(url)
        )

    finally:
        for path in {raw_file, final_file}:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except FileNotFoundError:
                    pass


async def download_and_compress(
    url: str,
    uid: int,
    req_id: int,
    stop_event: asyncio.Event,
    on_compress_start: Callable[[], Awaitable[None]],
    timeout: float = 180,
) -> tuple[str | None, str | None]:
    raw_file = None

    async def _pipeline():
        nonlocal raw_file

        result = await asyncio.to_thread(
            download_ig_media, url, uid, req_id, stop_event
        )

        if result.get("aborted", None) or stop_event.is_set():
            raise asyncio.CancelledError("Download aborted by user")

        if not result["success"]:
            raise RuntimeError(result["error"])

        raw_file = result["file_path"]
        file_size = os.path.getsize(raw_file) / (1024 * 1024)

        if file_size < 20:
            return raw_file, raw_file

        await on_compress_start()

        file_name = "_".join(
            str(os.path.basename(raw_file)).removesuffix(".mp4").split("_")[1:-1]
        )
        output_file_path = str(
            DOWNLOADS_DIR / "compressed" / f"{uid}_{file_name}.compressed_{req_id}.mp4"
        )

        compressed_file = await compressor(
            raw_file, output_file=output_file_path, stop_event=stop_event
        )
        return compressed_file, raw_file

    try:
        return await asyncio.wait_for(_pipeline(), timeout=timeout)
    except (asyncio.TimeoutError, asyncio.CancelledError):
        stop_event.set()

        if raw_file and os.path.exists(raw_file):
            os.remove(raw_file)
        raise


# ============================ #
# CODE BLOCK FOR INSTA POSTS
# ============================ #
async def download_ig_photos(
    url: str,
    uid: int,
    interactionid: int,
    stop_event: asyncio.Event | None,
    output_dir: str = str(DOWNLOADS_DIR / "raw" / "gallery_dl"),
) -> dict:

    os.makedirs(output_dir, exist_ok=True)
    parsed_url = urllib.parse.urlparse(url)
    query_param = urllib.parse.parse_qs(parsed_url.query)
    target_index = query_param.get("img_index", [""])[0]

    # the media_id and extension are filled up by gallery-dl's extractor for instagram
    filename_template = f"{uid}_" + "{media_id}" + f"_{interactionid}" + ".{extension}"
    output_dir = str(DOWNLOADS_DIR / "raw" / "gallery_dl/")

    #fmt: off
    gdl_download = [
        "gallery-dl",
        "--filename", filename_template,
        "--range", target_index,
        "--config-toml", str(PROJECT_ROOT/"gallery-dl"/"gdl-conf.toml"),
        "--directory", output_dir,
        url
    ]
    #fmt: on

    try:
        logger.debug("Initializing gallery-dl subprocess")
        gdl_sys_out = await run_cmd_cancellable(
            gdl_download, stop_event=stop_event, capture_stdout=True, timeout=60
        )

        # filenames returned in byte string with newlines
        filenames = gdl_sys_out.decode("UTF-8").splitlines()

        return {"success": True, "file_paths": filenames}

    except asyncio.CancelledError:
        logger.debug("download_ig_photos task was cancelled")
        for part_file in glob.glob(
            os.path.join(output_dir, f"{uid}_*_{interactionid}*")
        ):
            try:
                logger.debug("Removing the cached/part files, if any")
                os.remove(part_file)
            except OSError:
                logger.exception(f"Could not remove the file : {part_file}")
                pass
        raise
    except RuntimeError as e:
        raw_err = str(e)
        logger.warning(f"gallery-dl failed for {url}: {raw_err}")
        for part_file in glob.glob(
            os.path.join(output_dir, f"{uid}_*_{interactionid}*")
        ):
            try:
                logger.debug("Removing the cached/part files, if any")
                os.remove(part_file)
            except OSError:
                logger.warning(f"Could not remove the file : {part_file}")
                pass
        if any(
            keyword in raw_err.lower()
            for keyword in ["no such file", "failed to load", "filenotfound"]
        ):
            error_msg = "Failed to resolve cookies.txt file path"
        elif any(keyword in raw_err.lower() for keyword in ["http redirect", "login"]):
            error_msg = (
                "Post is private, age-restricted, or blocked by Instagram login."
                "(Cookies are either invalidated or don't have sufficient auth)"
            )
        elif any(keyword in raw_err.lower() for keyword in ["404", "not found"]):
            error_msg = (
                "Post not found (it may have been deleted, or source is incorrect)."
            )
        elif any(
            keyword in raw_err.lower()
            for keyword in ["429", "retry", "too many requests"]
        ):
            error_msg = "Requests are being rate-limited. Try again later."
        else:
            error_msg = raw_err
        return {"success": False, "aborted": False, "error": error_msg}

    except Exception as e:
        logger.exception("Exception raised while downloading insta post")
        for part_file in glob.glob(
            os.path.join(output_dir, f"{uid}_*_{interactionid}*")
        ):
            try:
                logger.debug("Removing the cached/part files, if any")
                os.remove(part_file)
            except OSError:
                logger.exception(f"Could not remove the file: {part_file}")

        return {"success": False, "aborted": False, "error": str(e)}


async def bg_extractor_insta_post(
    interaction: discord.Interaction, url: str, mark_spoiler: bool
):
    stop_event = asyncio.Event()
    cancel_view = CancelButtonUi(interaction.user.id, stop_event, url)
    guild = interaction.guild
    channel = interaction.channel

    await interaction.edit_original_response(
        content=f"{EMOJIS["loading"]} Downloading request...", view=cancel_view
    )

    async def notify_compression():
        logger.debug("Compressing a file")
        await interaction.edit_original_response(
            content=f"{EMOJIS["catJam"]} File too big, compressing... {EMOJIS["loading"]}",
            view=cancel_view,
        )

    output_files = None
    try:
        logger.debug("Downloading the instagram post")
        output_files = await download_and_compress_insta_posts(
            url=url,
            uid=interaction.user.id,
            req_id=interaction.id,
            stop_event=stop_event,
            on_compress_start=notify_compression,
            timeout=200,
        )

        logger.debug("Preparing attachments for discord embed")
        attachments = [
            discord.File(final_file, spoiler=mark_spoiler)
            for final_file, raw_file in output_files
        ]
        logger.debug("Replacing the original messaage with the attachments")
        await interaction.edit_original_response(
            content=None, attachments=attachments[:10], view=SimpleLinkUi(url)
        )

    except asyncio.CancelledError:
        logger.warning(
            f"Task aborted! By @{interaction.user.display_name} in {guild if guild else "DM"} #{channel if channel else "Unknown"}"
        )

    except asyncio.TimeoutError:
        logger.warning(
            f"Compressor timed out! {url} by @{interaction.user.display_name} in {guild if guild else "DM"} #{channel if channel else "Unknown"}"
        )
        await interaction.edit_original_response(
            content=f":x: Compressor timed out", view=SimpleLinkUi(url)
        )

    except RuntimeError as e:
        await interaction.edit_original_response(
            content=f":x: {e}", view=SimpleLinkUi(url)
        )
    except discord.HTTPException as e:
        logger.warning(f"{e.status}:{e.text}")
        await interaction.edit_original_response(
            content=f":x:Error >> HTTP {e.status} : {e.text}",
            embed=None,
            view=SimpleLinkUi(url),
        )
    except Exception as e:
        logger.exception(f"Failed to send the file. {str(e)[:100]}")
        await interaction.edit_original_response(
            content=f":x: Processing Failed\n{str(e)[:100]}", view=SimpleLinkUi(url)
        )

    finally:
        logger.debug("Clearing the download directory of the request")
        if output_files:
            for ftuple in output_files:
                for fpath in ftuple:
                    try:
                        os.remove(fpath)
                    except FileNotFoundError:
                        pass


async def download_and_compress_insta_posts(
    url: str,
    uid: int,
    req_id: int,
    stop_event: asyncio.Event,
    on_compress_start: Callable[[], Awaitable[None]],
    timeout: float = 200,
) -> list[tuple[str, str]]:
    output_files = []

    async def _pipeline():
        nonlocal output_files

        result = await download_ig_photos(url, uid, req_id, stop_event)

        if result.get("aborted") or stop_event.is_set():
            raise asyncio.CancelledError("Download aborted by user")

        if not result["success"]:
            raise RuntimeError(result["error"])

        raw_files = result["file_paths"]

        # compression flag to notify only once
        compression_needed = False
        DISCORD_UPLOAD_LIMIT = 20

        for raw_file in raw_files:
            file_size = os.path.getsize(raw_file) / (1024 * 1024)

            # if file size less than discord
            if file_size < DISCORD_UPLOAD_LIMIT:
                output_files.append((raw_file, raw_file))

            # compress the file otherwise
            else:
                if not compression_needed:
                    await on_compress_start()
                    compression_needed = True

                file_name = "_".join(str(os.path.basename(raw_file)).split("_")[1:-1])
                file_ext = os.path.splitext(raw_file)[1].lower().lstrip(".")
                output_file_path = (
                    str(DOWNLOADS_DIR / "compressed" / "gallery_dl/")
                    + f"{uid}_{file_name}.compressed_{req_id}"
                    + f".{file_ext}"
                )

                # use existing compression algorithm for video file
                if file_ext in {"mp4", "mkv", "webm", "mov"}:
                    compressed_file = await compressor(
                        raw_file, output_file=output_file_path, stop_event=stop_event
                    )

                    output_files.append((compressed_file, raw_file))
                # if by any chance image size > DISCORD_UPLOAD_LIMIT, do not compress
                # ostrich algorithm goes brrrr...
                else:
                    logger.error(f"Image file size > 20, for url: {url}")
                    output_files.append((raw_file, raw_file))

        return output_files

    try:
        logger.debug("Passing through compression pipeline")
        return await asyncio.wait_for(_pipeline(), timeout=timeout)
    except (asyncio.TimeoutError, asyncio.CancelledError):
        stop_event.set()

        # Remove raw and compressed files in case of failure
        if output_files:
            for ftuple in output_files:
                for fpath in ftuple:
                    try:
                        os.remove(fpath)
                    except FileNotFoundError:
                        pass

        raise


async def fetch_with_fallback(
    url: str,
    uid: int,
    req_id: int,
    stop_event: asyncio.Event,
    on_compress_start: Callable[[], Awaitable[None]],
    on_retry: Callable[[], Awaitable[None]],
    timeout: int,
) -> list[tuple[str, str]]:
    try:
        final_file, raw_file = await download_and_compress(
            url=url,
            uid=uid,
            req_id=req_id,
            stop_event=stop_event,
            on_compress_start=on_compress_start,
            timeout=timeout,
        )
        return [(final_file, raw_file)]

    except RuntimeError:
        await on_retry()
        return await download_and_compress_insta_posts(
            url=url,
            uid=uid,
            req_id=req_id,
            stop_event=stop_event,
            on_compress_start=on_compress_start,
            timeout=timeout,
        )
