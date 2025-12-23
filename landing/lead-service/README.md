# Helpo Lead Service (Cloud Run)

## Environment variables
- `SENDGRID_API_KEY`: SendGrid API key (optional; emails are skipped if missing)
- `EMAIL_FROM`: sender address, default `noreply@gethelpo.ai`
- `LEAD_COLLECTION`: Firestore collection name, default `landing_leads`
- `GOOGLE_CLOUD_PROJECT`: GCP project id (uses default credentials)

## Deploy (example)
```bash
gcloud builds submit --tag gcr.io/$PROJECT_ID/helpo-leads

gcloud run deploy helpo-leads \
  --image gcr.io/$PROJECT_ID/helpo-leads \
  --region europe-west3 \
  --allow-unauthenticated \
  --set-env-vars SENDGRID_API_KEY=...,EMAIL_FROM=noreply@gethelpo.ai,LEAD_COLLECTION=landing_leads
```

## Request contract (POST /lead)
```json
{
  "locale": "de",
  "vertical": "gastro",
  "recipient": "info@hybits.io",
  "name": "...",
  "business": "...",
  "whatsapp": "...",
  "email": "...",
  "city": "...",
  "message": "...",
  "page_url": "...",
  "page_path": "/de/gastro/",
  "utm_source": "...",
  "utm_medium": "...",
  "utm_campaign": "..."
}
```
