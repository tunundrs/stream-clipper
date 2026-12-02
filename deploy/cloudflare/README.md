# Cloudflare Worker (optional)

Optional worker for LLM scoring/chat endpoints. Free tier is enough for light use.

## Deploy

```powershell
cd deploy/cloudflare
npx wrangler login
npx wrangler deploy
```

Wrangler prints the worker URL. Verify:

```powershell
Invoke-RestMethod https://<worker>.workers.dev/health
```

## Configure

```powershell
$env:LLM_PROVIDER = "cloudflare_worker"
$env:LLM_ENDPOINT = "https://<worker>.workers.dev"
```

Optional auth:

```powershell
npx wrangler secret put WORKER_API_TOKEN
$env:LLM_API_KEY = "<token>"
```

Do not commit account IDs, worker URLs tied to personal accounts, or tokens.
