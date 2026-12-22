from src.config import PROJECT_ROOT
import tomllib

with open(PROJECT_ROOT / "pyproject.toml", "rb") as f:
    CONFIGS = tomllib.load(f)

VERSION_INFO = CONFIGS["project"]["version"]
WHATS_NEW = CONFIGS["configs"]["whats_new"]
STATUS = CONFIGS["configs"]["status"]
STREAM_URL = CONFIGS["configs"]["stream_url"]
