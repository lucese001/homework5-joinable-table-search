"""Serve the Explorer and forward its API requests to the local lexical service."""

from contextlib import asynccontextmanager
import os
from pathlib import Path

import httpx
from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles


ASSETS = Path(__file__).with_name("web_assets")
EXPLORER_VERSION = 16
GET = {"status", "home", "table", "viewport", "graph", "graph/article", "matches/evidence",
       "semantic/similar", "semantic/join", "clusters", "clusters/detail", "clusters/table", "clusters/locate", "search-results"}
POST = {"exact", "matches", "preview", "search-results"}


class ExplorerAssets(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def app():
    upstream = os.environ.get("MENTOR_EXPLORER_API", "http://127.0.0.1:8511").rstrip("/")

    @asynccontextmanager
    async def lifespan(application):
        async with httpx.AsyncClient(base_url=upstream, timeout=httpx.Timeout(50, connect=2), trust_env=False) as client:
            application.state.client = client
            yield

    async def page(request):
        return FileResponse(ASSETS / "index.html", headers={"Cache-Control": "no-cache"})

    async def health(request):
        return JSONResponse({"explorer_version": EXPLORER_VERSION, "api_url": upstream})

    async def proxy(request):
        action = request.path_params["action"]
        if action not in (GET if request.method == "GET" else POST):
            return JSONResponse({"message": "Operazione sconosciuta."}, status_code=404)
        try:
            response = await request.app.state.client.request(
                request.method, "/" + action, params=request.query_params.multi_items(),
                content=await request.body() if request.method == "POST" else None,
                headers={"Content-Type": "application/json"} if request.method == "POST" else None,
            )
        except httpx.RequestError:
            return JSONResponse({"code": "connection", "message": "API Explorer non raggiungibile. Verifica l’avvio e riprova."},
                                status_code=503)
        return Response(response.content, status_code=response.status_code, media_type="application/json",
                        headers={"Cache-Control": "no-store"})

    return Starlette(lifespan=lifespan, routes=[
        *(Route(path, page) for path in ("/", "/risultati", "/grafo", "/cluster", "/stato")),
        Route("/health", health),
        Route("/api/{action:path}", proxy, methods=["GET", "POST"]),
        Mount(f"/assets/v{EXPLORER_VERSION}", ExplorerAssets(directory=ASSETS), name="release-assets"),
        Mount("/assets", ExplorerAssets(directory=ASSETS), name="assets"),
    ])
