
# Chadbot

[Chadbot](https://github.com/MrParindiyal/chadbot) is a Discord bot built with Python and `discord.py`. It provides Discord slash commands, automatic media downloading and reposting, Gemini-powered answers and search, message cleanup, and a multiplayer-style Wordy game.


## Features
- **Automatic media embedding** - detects a supported link in a message and downloads it with `yt-dlp` or `gallery-dl`, with compression and cancellation support.
- **AI answers** - `/ask` sends a short prompt to Gemini.
- **AI search** - `/search` answers a query with Gemini search grounding.
- **Instagram commands** - `/insta` and `/insta_post` queue Instagram reels and posts for download.
- **Server moderation** - `/purge` cleans bot or other messages, while `/whitelist` and `/delist` control which non-owners may use moderation features.
- **Wordy** - `/wordy` starts a timed five-letter guessing game in a dedicated thread.
- **Utility commands** - `/ping`, `/info`, and `/version` report bot latency, server details, and build information.

## Requirements

- Python 3.14 or newer ([python.org](https://www.python.org/downloads/))
- [uv](https://docs.astral.sh/uv/#installation) package/project manager
- A Discord application and bot token ([Discord developer portal](https://discord.com/developers/applications/))
- FFmpeg and FFprobe ([FFmpeg website](https://ffmpeg.org/download.html))
- A Google Gemini API key [from Google AI Studio](https://aistudio.google.com/)

> [!NOTE]
> **`FFmpeg`/`FFprobe`** is required for media processing, and a **`Gemini API key`** is required for AI-related slash commands. All other functionality will still work normally without them.


## Setting up the requirements

- ### Python
`Python` (3.14 or newer) can be installed directly from official [python.org](https://www.python.org/downloads/) download page by following the instructions listed there. 

- ### uv
`uv` can be installed as per instructions listed on their [official page](https://docs.astral.sh/uv/getting-started/installation/), either through official standalone installer: 
```sh
#macOS and Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```
or through PyPI:
```sh
pip install uv
```

>[!NOTE]
> It is, however, recommended to install through the standalone installer script for ease of upgrades in the future.

- ### FFmpeg + FFprobe

The media related features use [FFmpeg](https://ffmpeg.org/download.html). \
FFmpeg can either be downloaded through package managers or directly as a lighter, static build. Both approaches are shown below : 
<details open>
  <summary><b><u>Static build</u></b> <i>(Click to expand/collapse)</i></summary>
  
  - Naviagate to <a src="https://ffmpeg.org/download.html">FFmpeg static build</a> section on the Downloads page, then choose the appropriate OS/architecture build with <code>GPL, static</code> tag (for example : <code>ffmpeg-master-latest-linux64-gpl.tar.xz</code>)  

  - Download the XZ compressed file with your method of choice.
  Following is the <code>curl</code> command :
 ```sh
 # Skip this command if already downloaded manually
 curl -LO https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz

 # Extract the file.
 tar -xJf ffmpeg-master-latest-linux64-gpl.tar.xz
 
 # Naviagate to the "bin" directory. 
 cd ffmpeg-master-latest-linux64-gpl/bin/
 ```

  - Copy the binaries into <code>/usr/local/bin/</code> :
  ```sh
  sudo install -m 755 ffmpeg /usr/local/bin/ffmpeg
  sudo install -m 755 ffprobe /usr/local/bin/ffprobe
  ```

  - Check and verify installation:
  ```sh
  # Verify through version:
  ffmpeg -version
  ffprobe -version

  # Validate installation path :
  which ffmpeg  #Expected output : /usr/local/bin/ffmpeg
  which ffprobe  #Expected output : /usr/local/bin/ffprobe


  # test ffmpeg : 
  # EXPECTED OUTPUT = test.mp4 video (5s) with colors and countdown 
  ffmpeg -f lavfi -i testsrc=duration=5:size=1280x720:rate=30 -c:v libx264 -preset ultrafast -crf 23 -t 5 -pix_fmt yuv420p test.mp4

  # test ffprobe : 
  # EXPECTED OUTPUT = details like Frames, duration, filesize, etc.
  ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate -show_entries format=duration,size -of default=noprint_wrappers=1 test.mp4
  ```

  <details open>
  <summary><u>Deleting the residue</u> <i>(optional)</i></summary>
  
  After clean installation, the compressed file and extracted folder can be deleted safely (along with the test.mp4).
  ```sh  
  cd ../../
  rm -rf ffmpeg-master-latest-linux64-gpl/ 
  rm -rf ffmpeg-master-latest-linux64-gpl.tar.xz
  ```
  </details>

</details>
<details>
<summary><b><u>Through package managers</u></b> <i>(Click to expand/collapse)</i></summary>

  On <code>Debian/Ubuntu</code>:
  ```sh
  sudo apt update
  sudo apt install ffmpeg
  ```
  
  On macOS with Homebrew:
  ```sh
  brew install ffmpeg
  ```
  On <code>Alpine</code>:
  ```sh
  sudo apk update
  sudo apk add ffmpeg
  ```
  
  Confirm that both tools are available:
  ```sh
  ffmpeg -version
  ffprobe -version
  ```
  Validate path:
  ```sh
  which ffprobe
  # /usr/bin/ffprobe
  
  which ffmpeg
  # /usr/bin/ffmpeg
  ```

</details>

> [!IMPORTANT]
> The code checks `/usr/local/bin/ffmpeg` for the binary. If FFmpeg is not in that location, update [`ffmpeg_location`](/src/media_utils.py#L37) in [`src/media_utils.py`](/src/media_utils.py) with the location returned by _`which ffmpeg`_.


- ### Discord setup

1. Open the [Discord Developer Portal](https://discord.com/developers/applications) and create an application.
2. Add a bot under **Bot** and copy its token. Be careful and do not share it with anyone.
3. Enable these **Privileged Gateway Intents**:
- Server Members Intent
- Message Content Intent
- Presence Intent

4. Under **OAuth2 > URL Generator**, select:
- `bot`
- `applications.commands`

5. Add (at least) these bot permissions:
- View Channels
- Send Messages
- Send Messages in Threads
- Create Public Threads
- Manage Threads
- Attach Files
- Embed Links
- Read Message History
- Manage Messages
- ... and more, based on your use case.
6. Open the generated URL and invite Chadbot to your server.

## Installation

Clone the repository:

```sh
git clone https://github.com/MrParindiyal/chadbot.git
cd chadbot
```

Verify `uv` installation:

```sh
uv --version
```

Install the locked Python dependencies:
```sh
uv sync
```

## Environment configuration
Create `.env` in the project root:
```sh
cp .env.example .env
```

Set your credentials and runtime mode:

```dotenv
DISCORD_SECRET=your_discord_bot_token
GEMINI_API=your_gemini_api_key
IS_DEV=False

```

| Variable | Required | Description |
| -- | -- | -- |
| `DISCORD_SECRET` | Yes | Discord bot token from the Developer Portal. |
| `GEMINI_API` | For `/ask` and `/search` | Google Gemini API key. |
| `IS_DEV` | No | Set to `True` only to load a local `src/__config__.py` override (for custom emoji IDs). Leave it unset or `False` for normal runs. |

Keep `.env` private. It is ignored by Git. 

> [!WARNING]
> Do not share or upload `DISCORD_SECRET`, `GEMINI_API` or `.env` file with anyone. These are sensitive credentials.

## Running the bot
On `Linux` or `macOS`:

```sh
# The script updates `uv`, installs dependencies, and starts `main.py`. 

./run.sh
```
```sh
# If it fails due to permission errors, You can also run it explicitly:
uv run main.py
```

On `Windows`, use:

```powershell
uv sync
uv run main.py
```

When startup succeeds, Discord logs the bot in and synchronizes slash commands globally. A successful startup is also logged as `Logged in successfully` in the console and `bot.log`.


## Commands

| Command | Description |
| --- | --- |
| `/ping` | Display gateway latency. |
| `/info` | Display latency, bot version, upload limit, and server member count. |
| `/version` | Display the bot version and recent changes. |
| `/ask <text>` | Ask Gemini a short question. (Not up-to-date) |
| `/search <text>` | Perform a Gemini-grounded (web) search. |
| `/insta <link> [spoiler]` | Download and share a video. |
| `/insta_post <link> [spoiler]` | Download and share posts (video or image, multiple files supported). |
| `/wordy [difficulty] [image_mode]` | Start a Wordy game. |
| `/purge <amount> [delete_others]` | Delete up to 10 messages in the channel (suitable permissions required). |
| `/whitelist <user>` | Add a user to the moderation allowlist. Administrator-only. |
| `/delist <user>` | Remove a user from the moderation allowlist. Administrator-only. |

> [!IMPORTANT]
> The bot also monitors messages containing one supported media URL. 
> | Tag | Effect |
> | -- | -- |
> |`SPOILER` | Mark downloaded attachments as spoilers|
> |`NODL` | Disable downloading for a message|
> |`KEEP` | Preserve the source message|

## Configuration

Project metadata and default bot presence settings are in [`pyproject.toml`](./pyproject.toml):

|Variable|Application|
|--|--|
|`status`| controls the bot status text|
| `stream_url`| controls the streaming activity URL|
|`whats_new`| appears in `/version`|
|`version`| controls the displayed release version|

Following are other customizations one can do:
|Variable|Application|Location|
|--|--|--|
|`cookies`|Path to cookies file|[gallery-dl/gdl-conf.toml](./gallery-dl/gdl-conf.toml)|
|`WORDY_TIMER`|Time durations for wordy game|[src/config.py](./src/config.py#L11)|
|`DOWNLOADS_DIR`|Path for downloading media|[src/config.py](./src/config.py#L9)|
|`IGNORE_DOMAINS`|Ignore domains during auto-download|[src/config.py](./src/config.py#L17)|
|`ratelimiter`|Ratelimit compressor|[src/media_utils.py](./src/media_utils.py#L13)|
|`ffmpeg_location`|Path to ffmpeg binary|[src/media_utils.py](./src/media_utils.py#L37)|
|`system_instruction`|System Instructions for Gemini responses|[src/gemini.py](./src/gemini.py#L16)|
|`model`|Gemini models for responses|`/ask`:[src/gemini.py](./src/gemini.py#L33)<br>`/search`:[src/gemini.py](./src/gemini.py#L45)|



## Troubleshooting

<details>
<summary>
<b>Slash commands do not appear</b>
</summary>

> Wait a few minutes after startup, confirm `applications.commands` was granted, and verify that the bot has permission to view the server and channel. Restarting the bot resynchronizes commands.
</details>

<details>
<summary>
<b>The bot starts but does not respond</b>
</summary>

> Verify that Message Content Intent is enabled in the Discord Developer Portal and in `discord.Intents`.
</details>


<details>
<summary>
<b><code>/ask</code> or <code>/search</code> fails</b>
</summary>

> Confirm `GEMINI_API` is set to a valid API key and that the key has access to the configured Gemini models.
</details>

<details>
<summary>
<b>Media downloads fail</b>
</summary>

> Confirm `ffmpeg` and `ffprobe` are installed, verify `data/downloads/` is writable, and inspect `bot.log` for the extractor or compression error.
</details>


<details>
<summary>
<b>A permission error occurs</b>
</summary>

> Reinvite the bot using the permissions listed above or grant the missing permission directly in Discord.
</details>

## Data and logs

- `bot.log` contains rotating application logs.
- `data/approved.txt` stores moderator allowlisted Discord user IDs.
- `data/downloads/` is used as temporary media storage and is ignored by Git.

> [!NOTE] 
> `approved.txt` is misconfigured at the moment, and soon will be replaced with a proper database to introduce bug fixes and new features.