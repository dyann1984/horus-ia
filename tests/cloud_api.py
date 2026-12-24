"""The API with accounts on, for the browser tests: `uvicorn tests.cloud_api:app`. Supabase is web/e2e/supabase.mjs, on this computer."""
import os

import httpx

os.environ.update(SUPABASE_URL="https://test.supabase.co", SUPABASE_ANON_KEY="sb_publishable_test")
from amonra import accounts, config  # noqa: E402  pylint: disable=wrong-import-position
from api.index import app  # noqa: E402,F401  pylint: disable=wrong-import-position


class Local(httpx.AsyncHTTPTransport):
    async def handle_async_request(self, request):
        request.url = request.url.copy_with(scheme="http", host="127.0.0.1", port=54321)
        return await super().handle_async_request(request)


config.AUTH_PER_MIN = 200  # the tests sign in many times
accounts.client = lambda: httpx.AsyncClient(timeout=12, transport=Local())
