import os

os.environ["CLOUDFLARE_WORKER"] = "1"

from workers import WorkerEntrypoint, asgi

from app.database import configure_cloudflare_database
from app.config import get_settings
from app.services.providers import configure_cloudflare_ai
from app.main import app


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        configure_cloudflare_database(self.env.HYPERDRIVE.connectionString)
        configure_cloudflare_ai(self.env.AI, get_settings().ai_model)
        return await asgi.fetch(app, request, self.env)
