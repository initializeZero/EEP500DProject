# Deploying CoursePilot to Azure Container Apps

| What | Choice | Why |
|---|---|---|
| Hosting | **Azure Container Apps**, consumption plan | Monthly free grant (180,000 vCPU-s, 360,000 GiB-s, 2 M requests). Scales to zero when idle. WebSockets work (Streamlit needs them). |
| Size | 1 vCPU, 2 GiB, **min 0 / max 1 replica**, sticky sessions | Streamlit keeps each session in memory, so the app must stay on one replica. Peak memory with embeddings is ~0.7 GB. |
| Image registry | Azure Container Registry, **Standard** | Free for 12 months on this student subscription. Azure for Students rejects ACR Tasks (`TasksOperationsNotAllowed`), so the script builds the image with **local Docker** (linux/amd64) and pushes it. `BUILD=acr` builds in Azure on subscriptions that allow it. |
| Environment | Workload-profiles environment, **Consumption** profile | Created explicitly. The CLI's newer default, *Express*, cannot pull images with a managed identity. |
| Secrets | Container Apps secrets | `OPENAI_API_KEY` and the access code are referenced as `secretref:`. They are never in the image, the logs or the page. |

## 1. Prerequisites (once)

```bash
brew install azure-cli
az login                       # sign in with the account that holds Azure for Students
az account show -o table       # check the subscription is "Azure for Students"
```

Start **Docker Desktop**: the image is built locally.

Have `OPENAI_API_KEY` in `CoursePilotProject/.env` (or exported). It is not needed with `REQUIRE_USER_KEY=1`.

**Optional:** put `COURSEPILOT_ACCESS_CODE=<something>` there too. If you don't, the first deploy generates one and prints it once.

## 2. Deploy

```bash
cd CoursePilotProject
bash deploy/azure/deploy.sh
```

The first run takes about 10–20 minutes. Most of it is the image build and the push of roughly 0.7 GB; the build installs CPU-only PyTorch and bakes in the MiniLM embedding model. The script ends by printing the URL.

**If a step fails with a network error** (`Connection reset`, `Read timed out`), run the same command again. Every step skips what already exists.

**Region.** Azure for Students subscriptions often only allow some regions. If a step fails with `RequestDisallowedByPolicy`, pick another region, for example:

```bash
LOCATION=westus2 bash deploy/azure/deploy.sh
```

**Key modes.**

| Mode | Command | Who pays for model calls |
|---|---|---|
| Server key (default) | `bash deploy/azure/deploy.sh` | Your `OPENAI_API_KEY`, unless a visitor enters their own key in Settings |
| Visitors' keys only | `REQUIRE_USER_KEY=1 bash deploy/azure/deploy.sh` | Each visitor. The server stores no OpenAI key at all |

Switching to `REQUIRE_USER_KEY=1` on an existing app also removes the stored server key.

**Redeploy after code changes:** run the same command. It builds a new image tagged with the git commit and updates the app in place. Secrets you don't pass again are kept.

## 3. Lock it down: required before you share the URL

Anyone who can open the app can spend the OpenAI key behind it. Use at least one of these. If you deploy with `REQUIRE_USER_KEY=1` there is no key behind it, and the access code only keeps strangers out.

1. **Access code (built in).** If `COURSEPILOT_ACCESS_CODE` is set, the app asks for it before rendering anything. `deploy.sh` always sets one on the first deploy.
2. **Microsoft sign-in (recommended on top).**
   - In the Portal, open the container app → **Authentication** → **Add identity provider** → **Microsoft**.
   - Choose *Create new app registration* and *Current tenant – single tenant*.
   - Set unauthenticated requests to *HTTP 302 Found redirect*.
   - Only accounts in your tenant can then reach the app.
   - If your school tenant does not allow app registrations, rely on the access code.
3. **Spending limits.**
   - **Azure:** Portal → *Cost Management* → *Budgets* → *Add*. For example $10/month, with an e-mail alert at 50% and 90%.
   - **OpenAI:** platform.openai.com → *Limits* → set a monthly budget for the key's project.

## 4. Operate

```bash
az containerapp logs show -n coursepilot -g coursepilot-rg --follow                 # live console logs
az containerapp show -n coursepilot -g coursepilot-rg --query properties.configuration.ingress.fqdn -o tsv
az containerapp update -n coursepilot -g coursepilot-rg --min-replicas 1            # keep warm for a live demo
az containerapp update -n coursepilot -g coursepilot-rg --min-replicas 0            # back to scale-to-zero afterwards
```

- **Cold start.** After idling, the first request starts a container. That takes about 20–40 s, and longer than the sample takes. Before a demo, open the URL once, or set `--min-replicas 1` for that hour.
- **Cost.** At 1 vCPU / 2 GiB the free grant covers about 50 active hours a month. Beyond that the app costs a few cents per active hour. Idle time at zero replicas costs nothing.
- Keeping one replica warm all month would exceed the grant (roughly $40–50/month), so only do it around demos.
- **Registry after 12 months:** the Standard registry starts billing (a few dollars/month). Switch to Basic or delete it.

## 5. What the deployed app does differently

| Setting (set by the image / script) | Effect |
|---|---|
| `COURSEPILOT_SESSION_ARCHIVE=0` | The Agent Lab does not save or list *earlier sessions*. On a shared server that archive would show every user's sessions. The current session's comparison still works and can be downloaded. |
| `HF_HUB_OFFLINE=1` | The embedding model is read from the image; nothing is downloaded at runtime. |
| `--server.maxUploadSize=50` | Uploads are limited to 50 MB per file. |
| `COURSEPILOT_REQUIRE_USER_KEY` | `1` means the visitor must enter their own key. `0` means the server key is used, and visitors may still enter theirs. |

**A visitor's own key** is entered in Settings (bottom right):
- It is checked once against OpenAI. Listing models costs no tokens.
- It is kept only in that browser session's server memory, and is used for that visitor's questions, decisions and Agent Lab replays.
- It is never written to disk, logs or reports. Error messages are redacted.
- The input field is cleared right after submission, and the key is never sent back to the page. *Forget my key* drops it.
- The server's own key is never sent to the page in any mode.

Not in the image: `.env`, `test_slide_docs/`, `eval/` (except the sample course and the benchmark summary the Agent Lab reads), `data/`, `tests/`, `docs/`. See `.dockerignore`.

## 6. Run the same image locally (optional)

```bash
docker build -t coursepilot .
docker run --rm -p 8501:8501 --env-file .env coursepilot     # http://localhost:8501
```

## 7. Remove everything

```bash
az group delete -n coursepilot-rg --yes --no-wait
```
