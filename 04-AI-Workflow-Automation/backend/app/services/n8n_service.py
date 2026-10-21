import httpx

from app.config import Settings


async def trigger_workflow(payload: dict, settings: Settings) -> tuple[str, dict]:
    if not settings.n8n_webhook_url:
        return "skipped", {"message": "N8N_WEBHOOK_URL is not configured; demo mode is active."}

    headers = (
        {"X-Webhook-Secret": settings.n8n_webhook_secret}
        if settings.n8n_webhook_secret
        else {}
    )
    try:
        async with httpx.AsyncClient(timeout=settings.workflow_timeout_seconds) as client:
            response = await client.post(settings.n8n_webhook_url, json=payload, headers=headers)
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Workflow failed ({type(exc).__name__})") from exc

    # n8n may answer with JSON, a JSON list, or plain text depending on the workflow.
    try:
        result = response.json()
    except ValueError:
        return "completed", {"response": response.text[:500]}
    return "completed", result if isinstance(result, dict) else {"response": result}
