# Helpo Landing Deploy Notes

## Lead Service (Cloud Run)
Service path: `landing/lead-service`

Required env vars:
- `SENDGRID_API_KEY` (optional; skips email if unset)
- `EMAIL_FROM` (default: `noreply@gethelpo.ai`)
- `LEAD_COLLECTION` (default: `landing_leads`)

Deploy example (EU region):
```bash
gcloud builds submit --tag gcr.io/$PROJECT_ID/helpo-leads landing/lead-service

gcloud run deploy helpo-leads \
  --image gcr.io/$PROJECT_ID/helpo-leads \
  --region europe-west3 \
  --allow-unauthenticated \
  --set-env-vars SENDGRID_API_KEY=...,EMAIL_FROM=noreply@gethelpo.ai,LEAD_COLLECTION=landing_leads
```

## Static Hosting

### Option A: Cloud Storage + Cloud CDN (recommended for 2 domains)
- Bucket 1 (europe-west3): `gethelpo.ai` → host `landing/de` + `landing/shared`
- Bucket 2 (asia-southeast2): `id.gethelpo.ai` → host `landing/id` + `landing/id/shared`

Sync example:
```bash
# Germany
rsync -av --delete landing/de/ /tmp/landing-de/
rsync -av landing/shared/ /tmp/landing-de/shared/

gsutil -m rsync -r /tmp/landing-de gs://gethelpo.ai

# Indonesia
rsync -av --delete landing/id/ /tmp/landing-id/
# landing/id already includes shared assets

gsutil -m rsync -r /tmp/landing-id gs://id.gethelpo.ai
```

Then:
- Create HTTP(S) Load Balancer with Cloud CDN enabled
- Add managed certificates for `gethelpo.ai` and `id.gethelpo.ai`
- Point DNS A/AAAA records to the load balancer IP

### Option B: Firebase Hosting (single site)
If you want to keep one hosting site and only map `id.gethelpo.ai` as a redirect,
point `id.gethelpo.ai` to the same site and add a redirect rule to `/id/umkm/`.
This is simpler but does not fully separate content.

## DNS
- `gethelpo.ai` → main landing (Germany)
- `id.gethelpo.ai` → Indonesia landing

## Lead Endpoint
Current forms post to: `https://lead.gethelpo.ai/lead`
Set `lead.gethelpo.ai` as a Cloud Run custom domain and enable HTTPS.
