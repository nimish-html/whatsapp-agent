"""python -m kapso_whatsapp entrypoint."""

from .server import configure_logging, run_aiohttp

if __name__ == "__main__":
    configure_logging()
    run_aiohttp()
