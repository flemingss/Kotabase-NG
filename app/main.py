from pathlib import Path
import json
import os
from datetime import datetime, timezone

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from core import (
    browse_nodes,
    browse_summary,
    build_grounding_context,
    chat_turn,
    decide_proposal,
    export_progress,
    get_due,
    get_frontier,
    get_node,
    grade_production,
    import_progress,
    list_proposals,
    log_production_review,
    log_review,
    process_immersion_text,
    run_advisor,
)

APP_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=APP_DIR / "templates")
templates.env.filters["tojson"] = lambda v: json.dumps(v, indent=2, ensure_ascii=False, default=str)

app = FastAPI(title="Kotabase", description="Japanese knowledge graph learning UI")
app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ.get("KOTOBASE_SESSION_SECRET", "dev-only-change-me"),
)
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")

KYOIKU_TIERS = [f"grade_{n}" for n in range(1, 7)]


def _next_card(*, introduce_new: bool = False) -> dict | None:
    due = get_due(1)
    if due:
        card = due[0]
        card["mode"] = "production"
        return card
    if introduce_new:
        frontier = get_frontier(1)
        if frontier:
            card = frontier[0]
            card["mode"] = "recognition"
            return card
    return None


def _format_due(due_at: str) -> str:
    from datetime import datetime, timezone

    due = datetime.fromisoformat(due_at)
    if due.tzinfo is None:
        due = due.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    delta = due - now
    if delta.total_seconds() <= 0:
        return "now"
    days = delta.days
    hours, _ = divmod(int(delta.total_seconds()) - days * 86400, 3600)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h"
    return f"{max(1, int(delta.total_seconds()) // 60)}m"


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    due_count = len(get_due(50))
    frontier_count = len(get_frontier(50))
    summary = browse_summary("kyoiku")
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "due_count": due_count,
            "frontier_count": frontier_count,
            "summary": summary,
        },
    )


@app.get("/review", response_class=HTMLResponse)
async def review_page(request: Request, new: bool = False):
    card = _next_card(introduce_new=new)
    return templates.TemplateResponse(
        request,
        "review.html",
        {"card": card, "introduce_new": new},
    )


@app.get("/review/card", response_class=HTMLResponse)
async def review_card_partial(request: Request, new: bool = False):
    card = _next_card(introduce_new=new)
    return templates.TemplateResponse(
        request,
        "partials/review_card.html",
        {"card": card, "introduce_new": new},
    )


@app.post("/review/{node_id}/rate", response_class=HTMLResponse)
async def rate_card(
    request: Request,
    node_id: str,
    outcome: str = Form(...),
    new: bool = Form(False),
):
    result = log_review(node_id, outcome)
    next_card = _next_card(introduce_new=new)
    return templates.TemplateResponse(
        request,
        "partials/review_result.html",
        {
            "outcome": outcome,
            "due_in": _format_due(result["fsrs"]["due_at"]),
            "next_card": next_card,
            "introduce_new": new,
        },
    )


@app.post("/review/{node_id}/answer", response_class=HTMLResponse)
async def answer_card(
    request: Request,
    node_id: str,
    answer: str = Form(...),
    new: bool = Form(False),
):
    result = grade_production(node_id, answer)
    next_card = _next_card(introduce_new=new)
    return templates.TemplateResponse(
        request,
        "partials/review_result.html",
        {
            "outcome": result["outcome"],
            "correct": result["correct"],
            "expected": result["expected"],
            "expected_reading": result["expected_reading"],
            "note": result["note"],
            "submitted": answer,
            "due_in": _format_due(result["fsrs"]["due_at"]),
            "next_card": next_card,
            "introduce_new": new,
        },
    )


@app.get("/frontier", response_class=HTMLResponse)
async def frontier_page(request: Request, tier: str | None = None):
    summary = browse_summary("kyoiku", tier)
    nodes = browse_nodes("kyoiku", tier, limit=200)
    return templates.TemplateResponse(
        request,
        "frontier.html",
        {
            "tier": tier,
            "tiers": KYOIKU_TIERS,
            "summary": summary,
            "nodes": nodes,
        },
    )


@app.get("/node/{node_id}", response_class=HTMLResponse)
async def node_detail(request: Request, node_id: str):
    node = get_node(node_id)
    if not node:
        return HTMLResponse("Not found", status_code=404)
    return templates.TemplateResponse(request, "node.html", {"node": node})


@app.get("/immersion", response_class=HTMLResponse)
async def immersion_page(request: Request):
    return templates.TemplateResponse(request, "immersion.html", {})


@app.post("/immersion", response_class=HTMLResponse)
async def immersion_process(
    request: Request,
    text: str = Form(...),
    context: str = Form(""),
):
    result = process_immersion_text(
        text,
        context=context or None,
        module="immersion",
        log_matches=True,
    )
    return templates.TemplateResponse(
        request,
        "partials/immersion_result.html",
        {"result": result, "text": text, "context": context},
    )


@app.get("/roleplay", response_class=HTMLResponse)
async def roleplay_page(request: Request):
    grounding = build_grounding_context()
    messages = request.session.get("roleplay_messages", [])
    return templates.TemplateResponse(
        request,
        "roleplay.html",
        {"grounding": grounding, "messages": messages},
    )


@app.post("/roleplay/start", response_class=HTMLResponse)
async def roleplay_start(request: Request):
    request.session["roleplay_messages"] = []
    turn = chat_turn([])
    request.session["roleplay_messages"] = turn["messages"]
    grounding = build_grounding_context()
    return templates.TemplateResponse(
        request,
        "partials/roleplay_chat.html",
        {"grounding": grounding, "messages": turn["messages"]},
    )


@app.post("/roleplay/message", response_class=HTMLResponse)
async def roleplay_message(request: Request, message: str = Form(...)):
    messages = request.session.get("roleplay_messages", [])
    turn = chat_turn(messages, message.strip())
    request.session["roleplay_messages"] = turn["messages"]
    grounding = build_grounding_context()
    return templates.TemplateResponse(
        request,
        "partials/roleplay_chat.html",
        {"grounding": grounding, "messages": turn["messages"]},
    )


@app.post("/roleplay/rate", response_class=HTMLResponse)
async def roleplay_rate(
    request: Request,
    node_id: str = Form(...),
    outcome: str = Form(...),
):
    result = log_production_review(node_id, outcome)
    grounding = build_grounding_context()
    messages = request.session.get("roleplay_messages", [])
    return templates.TemplateResponse(
        request,
        "partials/roleplay_chat.html",
        {
            "grounding": grounding,
            "messages": messages,
            "rate_notice": f"Logged {outcome} on {node_id} → next in {_format_due(result['fsrs']['due_at'])}",
        },
    )


@app.get("/advisor", response_class=HTMLResponse)
async def advisor_page(request: Request):
    pending = list_proposals("pending")
    decided = list_proposals("approved")[:5] + list_proposals("rejected")[:5]
    return templates.TemplateResponse(
        request,
        "advisor.html",
        {"pending": pending, "decided": decided},
    )


@app.post("/advisor/run", response_class=HTMLResponse)
async def advisor_run(request: Request, unmatched: str = Form("")):
    terms = [t.strip() for t in unmatched.replace("、", ",").split(",") if t.strip()]
    ids = run_advisor(terms or None)
    pending = list_proposals("pending")
    return templates.TemplateResponse(
        request,
        "partials/advisor_list.html",
        {"pending": pending, "notice": f"Created {len(ids)} proposal(s)."},
    )


@app.post("/advisor/{proposal_id}/decide", response_class=HTMLResponse)
async def advisor_decide(
    request: Request,
    proposal_id: int,
    approved: str = Form(...),
):
    decide_proposal(proposal_id, approved.lower() == "true")
    pending = list_proposals("pending")
    action = "approved" if approved else "rejected"
    return templates.TemplateResponse(
        request,
        "partials/advisor_list.html",
        {"pending": pending, "notice": f"Proposal #{proposal_id} {action}."},
    )


@app.get("/backup", response_class=HTMLResponse)
async def backup_page(request: Request):
    return templates.TemplateResponse(
        request,
        "backup.html",
        {"notice": None, "error": None},
    )


@app.get("/backup/export")
async def backup_export():
    payload = export_progress()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    body = json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    return Response(
        content=body,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="kotobase-progress-{stamp}.json"'
        },
    )


@app.post("/backup/import", response_class=HTMLResponse)
async def backup_import(
    request: Request,
    file: UploadFile = File(...),
    confirm: str = Form(""),
):
    if confirm != "replace":
        return templates.TemplateResponse(
            request,
            "backup.html",
            {
                "notice": None,
                "error": "Import cancelled — type replace in the confirm field to overwrite progress.",
            },
            status_code=400,
        )
    raw = await file.read()
    try:
        data = json.loads(raw.decode("utf-8"))
        counts = import_progress(data, replace=True)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return templates.TemplateResponse(
            request,
            "backup.html",
            {"notice": None, "error": f"Invalid JSON file: {exc}"},
            status_code=400,
        )
    except ValueError as exc:
        return templates.TemplateResponse(
            request,
            "backup.html",
            {"notice": None, "error": str(exc)},
            status_code=400,
        )
    except Exception as exc:
        return templates.TemplateResponse(
            request,
            "backup.html",
            {"notice": None, "error": f"Import failed: {exc}"},
            status_code=400,
        )
    return templates.TemplateResponse(
        request,
        "backup.html",
        {
            "error": None,
            "notice": (
                f"Restored progress — {counts['learner_state']} learner_state rows, "
                f"{counts['reviews']} reviews, {counts['encounters']} encounters, "
                f"{counts['advisor_proposals']} proposals."
                + (
                    f" Skipped {counts['skipped_count']} missing node_id(s) "
                    f"(graph drift): {', '.join(counts['skipped_node_ids'][:8])}"
                    + ("…" if counts['skipped_count'] > 8 else "")
                    if counts.get("skipped_count")
                    else ""
                )
            ),
        },
    )
