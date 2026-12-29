"""Send a real ASGI request without opening a network listener."""

import httpx

from .api import app


async def request(method, path, body=None):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://demo"
    ) as client:
        return await client.request(method, path, json=body)
