#!/bin/bash
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-gastro-direct-prod}"
REGION="${REGION:-europe-west3}"
IMAGE_URL="gcr.io/$PROJECT_ID/helpo-gastro"
JOB_NAME="pii-scrubber"
SCHEDULER_NAME="nightly-scrub"
SCHED_TZ="Europe/Berlin"

# Build image (assumes Dockerfile already builds app)
gcloud builds submit --tag "$IMAGE_URL"

# Create/Update Cloud Run Job
gcloud run jobs describe "$JOB_NAME" --region "$REGION" >/dev/null 2>&1 && JOB_EXISTS=1 || JOB_EXISTS=0
if [ "$JOB_EXISTS" -eq 1 ]; then
  gcloud run jobs update "$JOB_NAME" \
    --image "$IMAGE_URL" \
    --command "python" \
    --args "-m,app.worker.cron_scrubber" \
    --region "$REGION"
else
  gcloud run jobs create "$JOB_NAME" \
    --image "$IMAGE_URL" \
    --command "python" \
    --args "-m,app.worker.cron_scrubber" \
    --region "$REGION"
fi

# Scheduler trigger (HTTP to Cloud Run Jobs API)
SCHED_URL="https://$REGION-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/$PROJECT_ID/jobs/$JOB_NAME:run"
gcloud scheduler jobs describe "$SCHEDULER_NAME" --location "$REGION" >/dev/null 2>&1 && SCHED_EXISTS=1 || SCHED_EXISTS=0
if [ "$SCHED_EXISTS" -eq 1 ]; then
  gcloud scheduler jobs update http "$SCHEDULER_NAME" \
    --location "$REGION" \
    --schedule "0 3 * * *" \
    --time-zone "$SCHED_TZ" \
    --uri "$SCHED_URL" \
    --http-method POST
else
  gcloud scheduler jobs create http "$SCHEDULER_NAME" \
    --location "$REGION" \
    --schedule "0 3 * * *" \
    --time-zone "$SCHED_TZ" \
    --uri "$SCHED_URL" \
    --http-method POST
fi

echo "✅ PII scrub job deployed and scheduled."
