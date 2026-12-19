"""Local blinded annotation app: python -m demo.human_review --queue PATH."""
import argparse
from contextlib import asynccontextmanager
from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from src.evaluation.human import Queue, Review, Conflict

ASSETS = Path(__file__).with_name("human_assets")


def create_app(review):
    @asynccontextmanager
    async def lifespan(app):
        yield
        review.store.close()

    async def page(request):
        return FileResponse(ASSETS / "index.html", headers={"Cache-Control": "no-store"})

    async def api(request):
        try:
            if request.method == "POST":
                # Only same-origin browser requests; no cross-origin votes or simple forms.
                if request.headers.get("content-type", "").split(";")[0] != "application/json":
                    raise ValueError("Richiesta JSON richiesta")
                origin = request.headers.get("origin")
                if origin and origin != str(request.base_url).rstrip("/"):
                    raise ValueError("Origine non valida")
                body = await request.json()
                if request.url.path == "/api/revise":
                    await run_in_threadpool(review.revise, body["annotator"], body["task_id"], body["label"], body["receipt"],
                        body["revision"], body["event_id"], body.get("semantic_label"))
                else:
                    await run_in_threadpool(review.save, body["annotator"], body["task_id"], body["label"], body["receipt"], body.get("semantic_label"))
                result = {"saved": True}
            elif request.url.path == "/api/next":
                result = await run_in_threadpool(review.next, request.query_params["annotator"])
            elif request.url.path == "/api/history":
                p = request.query_params
                result = await run_in_threadpool(review.history,p["annotator"],p.get("task_id"),p.get("direction"))
            else:
                p = request.query_params
                result = await run_in_threadpool(review.table, p["annotator"], p["task_id"], p["side"],
                    int(p.get("offset", 0)), int(p.get("start", 0)))
            return JSONResponse(result, headers={"Cache-Control": "no-store"})
        except Conflict as exc:
            return JSONResponse({"message": str(exc)}, status_code=409)
        except (ValueError, KeyError, TypeError):
            return JSONResponse({"message": "Richiesta non valida. Ricaricare la coppia."}, status_code=400)
        except Exception:
            return JSONResponse({"message": "Impossibile caricare o salvare i dati. Voto bloccato; riprovare."}, status_code=503)

    return Starlette(lifespan=lifespan, routes=[Route("/", page), Route("/api/next", api),
        Route("/api/history", api), Route("/api/revise", api, methods=["POST"]),
        Route("/api/table", api), Route("/api/vote", api, methods=["POST"]),
        Mount("/assets", StaticFiles(directory=ASSETS))])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8504)
    args = parser.parse_args()
    if not args.queue.is_file():
        parser.error("Coda assente: prepararla con src.evaluation.human")
    import uvicorn
    uvicorn.run(create_app(Review(Queue(args.queue))), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
