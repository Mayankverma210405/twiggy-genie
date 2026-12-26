# Twiggy Genie

Order simulated food in six Indian cities through a browser or a Model Context Protocol client. The same PostgreSQL-backed services validate the basket for both routes. There is no payment gateway or real delivery.

[Open the app](https://twiggy-genie-omega-gules.vercel.app) · [REST API](https://twiggy-genie-omega-gules.vercel.app/docs) · [Architecture](ARCHITECTURE.md) · [Evaluation evidence](docs/evaluation.md)

## Reviewer quick start

[26 December verification results](docs/evaluation.md#26-december-release-checks) cover the local test suite, the public MCP endpoint and the simulated order lifecycle. For the implementation, see [how checkout handles approval and retries](ARCHITECTURE.md#approval-retries-and-delivery).

Open the public app in a fresh tab. **Bengaluru · Demo** works without a password. For a reusable test login, choose **Create account**, use a unique username and fictional address, then sign out and log in again. This avoids showing another reviewer's cart or orders. MCP clients use the [fresh test-token flow](#connect-an-mcp-client).

Turn on **Tool trace** and try “I have ₹300 and half an hour. Kuch spicy veg dikhao, no peanuts please.” Expect vegetarian picks with spice 4–5, a ₹300 ceiling, a 30-minute city estimate and the listed peanut exclusion. Try “show more”, “previous page” and then choose one dish. Check the preview and reply “no”. The quote closes and the cart stays intact.

## Try a meal with two dishes

Use a fresh Bengaluru demo with the ₹1,000 budget. Turn on Tool trace.

1. Ask “Bhai do dosa aur ek idli 1000 ke andar”. Try “compare options” and “kaunsa best hai”. These turns leave the cart empty.
2. Say “make dosa one” and “pehla wala”. The v1 demo should show a ₹544 review for a dosa and idli. Both items enter one cart together.
3. Ask “idli ki jagah medu vada kar do”. Check the proposed total and choose **Apply change**. Check the revised delivery estimate. The new cart still needs approval.
4. Ask “make dosa two”, choose **Apply change**, and verify ₹816. Say “no” and then “yes”. The declined quote cannot place an order.
5. To see a recovery, use a new demo and ask for “dosa and rasmalai”, then “replace rasmalai with idli”. The first request has no eligible shared restaurant in the Bengaluru catalogue.

Genie compares two to four distinct dish requests from one restaurant. A top pick favors the shortest ETA among displayed offers within 10% of the lowest displayed total. “Fastest” compares the options on the current page. Unsupported phrasing, overlapping dish names and unavailable combinations can require clarification. Name the item when changing a multi-item cart. The cart panel shows every line. Individual stepper buttons are for single-item reviews.

## Try an order

1. Open the app in a fresh browser session. Use the Bengaluru vegetarian demo, or select **Create account** to supply a username, password, address, city, diet, allergens and budget. A new demo gets its own identity. No shared credentials are needed.
2. Turn on **Tool trace** and ask “Mysore Masala Dosa without gluten”. Check the restaurant, price and estimated delivery time.
3. Send “make it two”, then select an option that fits the budget. Check the quote before approving. Decline to keep the cart. A later “yes” cannot approve that declined preview in chat.
4. To exercise the high-value path, start a fresh demo with a ₹4,000 budget, make the same search, ask for eight servings and select a quote above ₹2,000. It needs two separate approvals.
5. Follow order status in chat and the side panel. Cancellation is available before preparation starts, approximately the first 30 seconds of the simulator.

The agent handles search, follow-up selections and supported cart edits. “My usual” uses repeat dishes from the same customer's eligible order history. Try “new search” to clear price, time and spice preferences. Dietary restrictions persist. The optional Groq interpreter handles additional English and Hinglish phrasing. Unfamiliar wording can still require clarification.

## Implementation status

The app includes signup, login, isolated profiles, filtered discovery, menu lookup, cart edits, quote approval, simulated delivery, cancellation and a live cart. Genie uses the same eight MCP tools as external clients. Chat streams search criteria, tool progress and reply lines over authenticated server-sent events. Turn on **Tool trace** for names, timings and outcomes. All active orders update in the side panel. Chat shows up to two live delivery cards and a link to the full list. A browser refresh restores the latest reply and tool names. Voice input and read-aloud are available in supported browsers. Group orders are outside this build.

For a Hinglish demo, start a fresh Bengaluru session. Try “kuch teekha”, then “kuch meetha dikhao”. The second request switches to desserts and drops the inherited spice requirement. Try “new search”, “bhai do dosa chahiye”, then “pehla wala” to review the first choice. “Okiee” leaves the review open. Reply “no” to decline. These phrases work with the optional model disabled.

### Multiple deliveries

In the Bengaluru demo, try “under ₹300”, “spicy”, “option 2” and check the ₹184 Kadai Paneer preview before replying “yes”. Then choose **Place another order**, **Show menu** and **Option 2**. Check the separate ₹341 Medu Vada preview. After approval both deliveries should be visible together if the first is still in progress. The cart budget applies per order. The ₹525 in progress is the sum of active orders.

- Ask “my orders” or “what’s on the way?”. Use “track order 1” for a specific order. With multiple deliveries, “track my order” asks which one. A number in the next reply selects a tracking record.
- Open **Your orders** to see all active deliveries, cancel a particular eligible order or page through **Past orders**. On a phone, tap a delivery update or the shopping bag. Chat cancellation requests direct you to the confirmation control.
- Refreshing the page restores orders for the current identity. Signed-in customers can log in again for their account history. A demo uses a tab session and a temporary identity. Starting a new demo creates a different user. The conversation stores the last reply, not a full transcript.

### Browse by name

In a fresh Bengaluru vegetarian demo try “show me the menu for options under 500”, “have only three options?”, “show more” and “previous page”. Each page shows up to three restaurants with one dish each. “Rasmalai large” identifies a visible choice. “Give me one Rasmalai large” opens a preview for a unique match on the current page. A spelling correction only runs a search. Check the dish and price before selecting it.

Twiggy uses a bearer token in the tab’s session storage. If sync fails, try **Sync now** first. **Reset this tab** signs out after confirmation. A demo user will lose access to that demo’s cart and history. Placed orders keep running. With storage disabled the app can keep a session in memory until reload.

### Voice demo

On HTTPS or localhost, tap the microphone, allow access and say “dosa without gluten”. Check the transcript before pressing Send. Select **Read aloud** under the latest response. Dictation uses the browser’s Indian English recognizer. It can mishear names, quantities and restrictions. A voice result only fills the draft, even when the transcript says “yes”. A preview still needs explicit approval. Type the request if dictation is unavailable.

The browser may process speech online. The app sends no raw audio to the commerce API. Read-aloud uses the public reply without the order ID or tool trace. See [voice checks](docs/conversation-checks.md) for a manual test.

## Evaluation results

Local run on 25 December 2026 using the official dataset, PostgreSQL, the chat API and the MCP server. This run used deterministic interpretation with Groq disabled.

| Metric | Result |
|---|---:|
| Task success across all supplied cases | 34/40 (85%) |
| Observed constraint violations | 0/40 (0%) |
| Mean MCP tool calls per case | 2.50 |
| Mean end-to-end case latency | 130.3 ms |
| p95 end-to-end case latency | 256.0 ms |
| Model API cost for the run | USD 0 (no provider calls) |

The 40 cases use 13 distinct prompts. The runner checks a preview followed by a simulated decline for eligible picks. It also credits correct refusals and clarifications. Six cases received no success credit because the requested outcome could not be demonstrated. See [methodology and limitations](docs/evaluation.md) and [case records](docs/evaluation.json). These results do not estimate hidden-test performance or live provider latency.

## Connect an MCP client

The public Streamable HTTP endpoint is `https://twiggy-genie-omega-gules.vercel.app/mcp`. The site root is the browser app. Opening the MCP URL without credentials should return HTTP 401.

Create a new evaluation profile from a private terminal. The API returns one field, `{"token":"..."}`. Every successful request creates an isolated customer, even for the same profile.

```bash
BASE=https://twiggy-genie-omega-gules.vercel.app
TOKEN=$(curl -fsS "$BASE/api/eval/token" \
  -H 'Content-Type: application/json' \
  -d '{"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}' \
  | python -c 'import json,sys; print(json.load(sys.stdin)["token"])')
```

Use the value in the client's private bearer-token field or set the HTTP header `Authorization: Bearer <token>`. Use the actual value in place of the placeholder. Keep it out of screenshots, chat prompts and Git. The session lasts 24 hours. Omitted evaluation budgets default to ₹500. Diets are `veg`, `jain`, `eggetarian` and `nonveg`. Supported allergen tags are `peanut`, `tree_nut`, `egg`, `gluten`, `dairy`, `soy` and `shellfish`.

| Tool | Example use |
|---|---|
| `search_restaurants` | Search by dish, cuisine, spice, budget, rating or ETA. Returns one eligible pick per matching restaurant. |
| `get_menu` | Set `restaurant_id` to `R001` for the eligible Bengaluru menu. |
| `view_cart` | Read the contents, total and current version. |
| `add_to_cart` | Use the returned dish ID and latest `expected_version`. Supports add, set, remove and swap. For an atomic multi-dish add, include up to three more distinct lines in `additional_items`, each with `dish_id` and `quantity`. |
| `preview_order` | Obtain an expiring quote for this version and show the exact basket to the customer. |
| `place_order` | Submit the preview ID after approval. If challenged, wait for another approval before sending both IDs. |
| `track_order` | Read the customer's simulated order using its returned ID. |
| `cancel_order` | Cancel an eligible order on the customer's explicit request. |

### Reproduce the independent Inspector check

With Linux Node 24, npm and Python 3.12 on the path, run the following in the repository. The pinned [MCP Inspector](https://github.com/modelcontextprotocol/inspector) CLI runs separately from the app. The script creates a new evaluation identity, uses a temporary private configuration and checks all eight typed tools, the empty cart and the menu. It does not add items or place orders.

```bash
npm exec --yes --package=@modelcontextprotocol/inspector@2.20.0 -- python -m scripts.verify_inspector --target production
```

Omit `--target production` for a local API on port 8001. To check every tool with the independent client, start the local server against the seeded development database and run the following. This command explicitly approves one simulated vegetarian dosa within ₹500, tracks it and cancels it. The script rejects this mode on the production target.

```bash
npm exec --yes --package=@modelcontextprotocol/inspector@2.20.0 -- python -m scripts.verify_inspector --local-checkout
```

The Inspector check verifies the protocol. Each assistant may have different support for custom authorization headers.

## Run locally

Use Python 3.12, PostgreSQL with `psql` and `createdb`, and Linux Node 24 with npm. The example uses Ubuntu with a running PostgreSQL service and a database role matching the OS user. Create a fresh development database for the first run. Download the [official India AI Open v1 dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) separately. Place the unchanged ZIP at `data/raw/twiggy_genie_v1.zip`.

```bash
git clone https://github.com/Mayankverma210405/twiggy-genie.git
cd twiggy-genie
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
mkdir -p data/raw
# Copy the supplied v1 ZIP to data/raw/twiggy_genie_v1.zip before continuing.
python -m scripts.validate_data
createdb twiggy_dev
export DATABASE_URL="postgresql://$(id -un)@/twiggy_dev?host=/var/run/postgresql"
python -m scripts.seed_catalogue
for schema in auth accounts orders placement chat; do
  psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f "backend/database/$schema.sql" || exit 1
done
python -m scripts.verify_catalogue
bash frontend/run.sh build
GROQ_API_KEY='' python -m uvicorn app:app --host 127.0.0.1 --port 8001
```

Open [the local app](http://127.0.0.1:8001). Use `app:app` so the MCP gateway is installed. Keep the same local database export in each terminal. For model-assisted chat, configure an existing `GROQ_API_KEY` in a private root `.env` using `.env.example` as a template and restart without the empty-key override. For Vite hot reload, use `bash frontend/run.sh dev` with the API running on 8001.

### Test

With a seeded local test database and both ports 8000 and 8001 free, run `bash scripts/check_release.sh`. It builds the app, starts both test servers, runs the regression suite, MCP, order and chat checks and the v1 evaluation, then stops its servers. It creates test customers and simulated orders in the local database. Model calls are disabled for this run.

See [conversation checks](docs/conversation-checks.md) for the individual commands and live-model test. The current release check also covers the exact ₹2,000 boundary. See [database reliability](docs/database-reliability.md) for the earlier disconnect investigation.

## Deployment

The root FastAPI project builds the Vite frontend with `vercel.json` and serves it on the same origin as the API and MCP gateway. The configured function region is Singapore. Set the database URL and optional Groq key as server-side variables. Apply the SQL files to the intended database before deploying. Verify the root page, public menu, authenticated chat and Inspector separately after each release. The health endpoint alone does not query PostgreSQL.

From a clean commit run `python -m scripts.check_submission` for required files, commit dates in IST and a limited credential scan of the current branch history. Review the diff as well.

After pushing, run `python -m scripts.check_public` in the local checkout. It compares public GitHub metadata and main with HEAD. The production check expects the Git-connected build to expose VERCEL_GIT_COMMIT_SHA to the server. Only a validated 12-character prefix appears in `/health`. If the revision is missing, check Vercel's system environment variable setting and the deployment source. Missing evidence does not establish an incorrect deployment.

For the combined post-deploy check, activate the Python environment and run `bash scripts/check_live.sh` in Ubuntu. This runs deployment, follow-up, history and Inspector checks against the public URL. It waits for the deployed Git revision to match local HEAD before creating test customers. It uses the Linux Node runtime cached by the frontend build when present. Each check gets a fresh demo identity. The default run does not place an order. Adding `--simulate-orders` explicitly creates and attempts to cancel two simulated production orders. That test creates permanent demo records and needs to finish cancellation within the simulator window.

Run `python -m scripts.smoke_limits --target production --compare` to check that the assistant picks the shortest displayed ETA after two constrained searches. The script checks that the cart stays empty. Rules can answer this comparison, so a pass gives no evidence of a Groq call or its cost.

For just the deployment check after pushing to the connected main branch run `python -m scripts.check_deployment --target production --wait 180`. It waits for the Vite bundle with voice and suggested replies, plus the streaming routes. It creates one demo identity and saves search turns. It checks the HTML response, authentication, streamed event contents, saved answers and the empty cart. It stops before checkout. Verify event timing and order progress separately in a browser. The script cannot establish whether a proxy buffers partial responses.

Run `python -m scripts.smoke_followups --target production` to replay a fresh demo up to an over-budget selection. It verifies the saved alternatives and an empty cart. The local version also previews a valid alternative and declines it. See [follow-up checks](docs/conversation-checks.md#spoken-choices-and-budget-recovery).

## AI assistance log

- 22–23 December 2026 · ChatGPT assisted with schema design, catalogue validation, FastAPI routes, order tests and investigating intermittent PostgreSQL disconnects.
- 24 December · ChatGPT assisted with MCP integration, the React interface, deployment, conversation routing and the evaluation harness.
- 25 December · Codex assisted with checkout ETA, approval boundary tests, Inspector checkout, SSE streams, English and Hinglish routing, hostile-description checks, dictation and read-aloud, deployment checks, reporting, local checks and documentation.
- 25 December · Codex helped turn a dictation transcript into regression tests and implement contextual replies, combined option and quantity requests, and budget alternatives.
- 25 December · Codex helped reproduce the disappearing first order, add the authenticated order list and shared delivery stream, and test multi-order chat, cancellation and UI recovery.
- 25 December · Codex helped replay menu questions, preserve dish sizes, add safe name selection, test tab recovery and keep the second approval visible after a follow-up.
- 25 December · Codex helped replay an unfamiliar bilingual request, normalize budget and duration phrases, add release checks and review the evaluation gaps.
- 25 December · Codex assisted with late allergy restrictions, ranking and cart recovery, multi-dish search, Hinglish substitutions, versioned edits and the associated tests and deployment helper.
- 26 December · Codex reran the local suite, checked the public app and MCP endpoint, and helped document verification results and prepare the release commands.

The public links can serve an earlier revision until these changes are deployed. This repository describes a competition simulation. Catalogue metadata and ETA estimates are limited to the supplied data.
