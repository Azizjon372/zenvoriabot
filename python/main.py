import asyncio
import threading
import uvicorn
import config
from server import app
import bot


def run_server():
    uvicorn.run(app, host="0.0.0.0", port=config.PORT, log_level="info")


async def main():
    # Start FastAPI server in a background thread
    t = threading.Thread(target=run_server, daemon=True)
    t.start()
    # Run bot polling
    await bot.main()


if __name__ == "__main__":
    asyncio.run(main())
