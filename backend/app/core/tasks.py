import json

from google.cloud import tasks_v2

from app.core.config import settings


def _get_client() -> tasks_v2.CloudTasksClient:
    return tasks_v2.CloudTasksClient()


def enqueue_whatsapp_event(payload: dict, tenant_id: str):
    """
    Pushes the WhatsApp payload to Cloud Tasks.
    """
    # Local dev bypass: just log and return
    if settings.ENV == "dev" and not settings.WORKER_SERVICE_URL:
        print(f"[LOCAL TASK] tenant={tenant_id} payload={payload}")
        return "local-task"

    project = settings.GCP_PROJECT
    queue = settings.CLOUD_TASKS_QUEUE
    location = settings.GCP_REGION

    # Construct the fully qualified queue name
    client = _get_client()
    parent = client.queue_path(project, location, queue)

    # The worker URL (internal Cloud Run URL)
    url = f"{settings.WORKER_SERVICE_URL}/worker/process"

    # Create the task
    task = {
        "http_request": {
            "http_method": tasks_v2.HttpMethod.POST,
            "url": url,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"payload": payload, "tenant_id": tenant_id}).encode(),
            # OIDC Token is CRITICAL for security between Cloud Run services
            "oidc_token": {"service_account_email": settings.TASK_SA_EMAIL},
        }
    }

    try:
        response = client.create_task(request={"parent": parent, "task": task})
        return response.name
    except Exception as exc:
        # Log critical failure - this means data loss if not handled
        print(f"CRITICAL: Failed to enqueue task: {exc}")
        raise


def enqueue_request_owner_voice_summary(payload: dict, tenant_id: str):
    """
    Sends a Handwerk owner voice-summary task to Cloud Tasks.
    """
    if settings.ENV == "dev" and not settings.WORKER_SERVICE_URL:
        print(f"[LOCAL TASK] tenant={tenant_id} payload={payload}")
        return "local-task"

    project = settings.GCP_PROJECT
    queue = settings.CLOUD_TASKS_QUEUE
    location = settings.GCP_REGION
    client = _get_client()
    parent = client.queue_path(project, location, queue)
    url = f"{settings.WORKER_SERVICE_URL}/worker/requests/owner-summary"
    task = {
        "http_request": {
            "http_method": tasks_v2.HttpMethod.POST,
            "url": url,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(payload).encode(),
            "oidc_token": {"service_account_email": settings.TASK_SA_EMAIL},
        }
    }
    try:
        response = client.create_task(request={"parent": parent, "task": task})
        return response.name
    except Exception as exc:
        print(f"CRITICAL: Failed to enqueue owner summary task: {exc}")
        raise
