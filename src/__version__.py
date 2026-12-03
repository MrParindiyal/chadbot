import tomllib

with open("./pyproject.toml", "rb") as f:
    CONFIGS = tomllib.load(f)

VERSION_INFO = CONFIGS["project"]["version"]
WHATS_NEW = CONFIGS["project"]["whats_new"]
