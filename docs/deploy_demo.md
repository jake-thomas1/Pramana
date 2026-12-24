# Put the public demo online

The demo answers questions about three public Adani Enterprises reports. The
website runs on Vercel and the backend on Google Cloud Run.

| Protection | How |
|---|---|
| No uploads or saved chats | Those routes do not exist when `DEMO_MODE=1` |
| Only public reports | `backend/Dockerfile` copies the three reports by name |
| Only the website can ask | The backend checks a shared `DEMO_KEY` |
| Limits | 10 questions per visitor per day, 100 in total per day, 2 at once |

Visitors' addresses are hashed before they reach the backend, and only kept in memory.

**Cost:** Vercel's Hobby plan is free for personal projects. Google Cloud needs a
billing account with a payment method. Cloud Run has a free monthly allowance and
sleeps when idle, but storing the image can cost a little. Set a budget alert
(step 5) and check [current prices](https://cloud.google.com/run/pricing).

## 1. Set up Google Cloud

Create a project at <https://console.cloud.google.com> with billing turned on, and
install the [gcloud CLI](https://cloud.google.com/sdk/docs/install). Then, from the
`ps2_medhavi` folder (replace `YOUR_PROJECT_ID`):

```powershell
gcloud auth login
```
```powershell
gcloud config set project YOUR_PROJECT_ID
```
```powershell
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
```
```powershell
gcloud artifacts repositories create pramana --repository-format=docker --location=us-central1
```

## 2. Build and start the backend

`.gcloudignore` makes sure only the code and the three reports are uploaded.

```powershell
gcloud builds submit --config backend/cloudbuild.yaml --substitutions "_IMAGE=us-central1-docker.pkg.dev/YOUR_PROJECT_ID/pramana/demo"
```
```powershell
gcloud run deploy pramana-demo --image us-central1-docker.pkg.dev/YOUR_PROJECT_ID/pramana/demo --region us-central1 --memory 2Gi --cpu 1 --cpu-boost --timeout 300 --concurrency 20 --max-instances 1 --allow-unauthenticated
```

Keep `--max-instances 1`: the limits are counted in memory, so a second instance
would double them. Note the service URL it prints.

## 3. Add the keys to the backend

Make a long random `DEMO_KEY`. This copies one to the clipboard:

```powershell
([guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')) | Set-Clipboard
```

In the Cloud Run console open **pramana-demo → Edit & deploy new revision →
Variables & Secrets**, add these and deploy:

| Name | Value |
|---|---|
| `NVIDIA_KEY` | your NVIDIA key |
| `GEMINI_API_KEY_1` | your Gemini key |
| `DEMO_KEY` | the random value |

Use separate API keys from the ones on your laptop, so you can switch the demo off
without breaking your own copy.

Optional: `DEMO_VISITOR_DAILY_LIMIT`, `DEMO_TOTAL_DAILY_LIMIT`, `DEMO_MAX_AT_ONCE`.

## 4. Put the website on Vercel

At <https://vercel.com/new> import the GitHub repository and set
**Root Directory** to `frontend`. Add these environment variables, then deploy:

| Name | Value |
|---|---|
| `NEXT_PUBLIC_DEMO` | `1` |
| `BACKEND_URL` | the service URL from step 2 |
| `DEMO_KEY` | the same random value |

`NEXT_PUBLIC_DEMO` is read when the site is built, so redeploy after changing it.

## 5. Check it

- Open the site and ask one of the suggested questions. The first answer after a
  quiet spell takes longer, because the backend has to wake up.
- Open `SERVICE_URL/ingest/files`. It should say `Not Found`.
- In Google Cloud **Billing → Budgets & alerts**, add a small budget. It emails
  you; it does not stop spending.

To take the demo offline:

```powershell
gcloud run services delete pramana-demo --region us-central1
```

## Limits to know about

- The daily counts reset when the backend restarts, including after it has been
  asleep. Your providers' own free limits are the final stop.
- NVIDIA's free service sometimes stalls. Gemini then takes over, but its free tier
  allows only 15 calls a minute, so an answer can take a minute or two, and a few
  visitors at once may be asked to try again.
- Changes to the code need steps 2 (both commands) again. Vercel redeploys the
  website by itself after each push to `main`.
