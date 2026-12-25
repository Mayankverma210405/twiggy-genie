# How an order moves through Twiggy Genie

The web assistant and external assistants share a tool contract. The authenticated Python services decide what can enter a cart and whether an order can be placed. An AI provider interprets language only when needed.

```mermaid
flowchart TD
    Web[React web chat] --> Chat[FastAPI chat route]
    Chat --> Engine[Versioned conversation]
    Engine -->|Ambiguous input| Groq[Structured language interpretation]
    Groq -->|Validated fields| Engine
    Engine -->|Python MCP client| Gateway[Streamable HTTP gateway]
    Other[External MCP client] -->|Bearer token| Gateway
    Gateway --> Services[Catalogue, cart and order services]
    REST[Authenticated commerce routes] --> Services
    Services --> DB[(PostgreSQL)]
    Chat --> DB
    Chat -->|SSE reply and tool events| Web
    REST -->|Order status events| Web
```

## Boundaries

- The Vite build is served by FastAPI. The app entry point attaches the MCP middleware. The in-process MCP client uses HTTPX ASGI transport, including initialization, tool dispatch and bearer authentication, without an outbound network round trip to its own deployment. External clients connect to the public HTTPS endpoint.
- Registration stores a salted scrypt password hash. Evaluation users have no password. Session tokens expire after 24 hours. PostgreSQL stores token digests. Tool handlers derive identity from the request's authenticated profile. A tool argument cannot select another customer.
- The deterministic parser handles clear searches, choices and approval commands. Optional Groq calls use structured outputs for food constraints and selection intent. The application supplies compact context, including active restrictions, prices and ETAs for up to three picks. It leaves credentials, addresses, raw restaurant descriptions and confirmation IDs out of the constructed context. User-entered text can still contain personal information.
- The chat endpoint reserves a version in PostgreSQL before running tools. A stale version or competing request returns a conflict. The server persists a bounded set of fields, including choices, filters and the pending quote. On refresh the client recovers the latest turn. The live trace shows tool names, status and elapsed milliseconds. Only names persist across a refresh.
- The external client owns its conversation and must actually ask for consent. A confirmation ID binds a quote to an account and basket. Possession of that ID alone cannot prove that an external assistant displayed the quote to its human user.

## Data model

| Tables | Responsibility |
|---|---|
| `users`, `credentials`, `user_profiles`, `sessions` | Identity, login, restrictions, address, budget and session expiry |
| `restaurants`, `dishes` | Unchanged official IDs, city, coordinates, open flag, menu, price, preparation time and dietary metadata |
| `carts`, `cart_items` | One versioned basket per user, with per-dish quantities and a last-edit marker for recovery |
| `order_confirmations` | Expiring snapshot of the user's basket with optional second challenge |
| `orders` | One order per consumed confirmation, saved quote, placement time and simulator state |
| `genie_chats` | Per-user version, busy deadline and persisted conversation state |

## Search, pricing and ETA

Search filters the open catalogue by city and constraints before ranking. By default the service sorts by descending dish rating, then shorter ETA, lower price and dish ID. Price or ETA priority applies before the service chooses one dish per restaurant. A count is the number of qualifying restaurants. “My usual” looks for a repeated dish across at least two of the last 20 delivered or delivery-aged noncancelled orders. It searches the current catalogue again.

Search uses supplied latitude and longitude as a pair or the city's reference coordinates. Travel minutes are rounded up from Haversine distance in kilometres multiplied by 60 and divided by 25. Preparation minutes are added to travel. Checkout has a saved city and an optional address string, without address coordinates. It uses the city estimate, a single delivery journey and the slowest dish preparation time assuming parallel preparation. A coordinate-based search can therefore differ from the checkout estimate.

Cart operations validate every item in the proposed basket against the authenticated profile, city, restaurant availability, single-restaurant rule and aggregate budget. The total uses stored rupee prices and requested quantities. Conversational filters are additional constraints in the agent. They do not permanently change the account.

## Approval, retries and delivery

1. The service locks the basket, validates it and stores a five-minute preview. The web review contains item quantities, unit prices, destination, estimated minutes and total. Approval IDs stay server-side for web chat.
2. Placement locks the customer's confirmation and checks ownership, expiry, previous use, cart version and the current quote. A change requires another preview. A pre-deployment quote without ETA may require a fresh review after the upgrade.
3. Above ₹2,000, the first authorized submission issues a second challenge. The next approval must include both IDs. At ₹2,000 a single approval suffices.
4. Order insertion, cart clearing and version advancement share a transaction. A unique confirmation key prevents duplicate orders. On an uncertain commit the service checks for its own generated order ID before reporting the result.
5. Tracking computes status from database time. The simulated milestones are placed at 0 seconds, accepted at 10, preparing at 30, out for delivery at 60 and delivered at 90. Cancellation is allowed before preparation. The client receives order changes over a separate authenticated event stream.

The simulator avoids background jobs. Its accelerated state clock is independent of the customer-facing ETA in minutes. No external payment or dispatch occurs.

## Streaming and recovery

- `POST /api/chat` returns one JSON response for tests and integrations. The browser uses `POST /api/chat/stream` with the same body and bearer authentication. Both reserve a version before starting work. The stream emits provisional search criteria before the MCP read, then tool start and end events. A failed search can reset provisional text. Final reply lines and the completed review are sent after saving the turn. Groq supplies structured interpretation, so no raw model tokens are shown.
- The browser accepts approval controls only from a completed saved reply. A lost response requires a read-only sync. It never resends the write automatically. The application retains the running task if the client disconnects, but a process termination can still interrupt it. A 90-second lease bounds a stuck turn.
- `GET /api/orders/{order_id}/events` verifies ownership before returning a stream. Each connection sends the current snapshot and checks for changes every three seconds for up to 18 seconds. Each check releases its database connection before sleeping. Reconnecting fetches the current status and rechecks authentication. The single-order stream ends on delivery or cancellation. This design trades repeated reads for a simple simulator without a separate message broker.
- The browser uses fetch with a bearer header for both streams. Approval IDs, tool arguments and raw tool outputs stay out of the trace.

## Order history and live deliveries

The browser reads `GET /api/orders/events` with the same bearer header. Each event contains the authenticated account's current orders, their combined value and the first six terminal orders. The browser reconnects while any delivery is active. It reloads on placement, cancellation, refresh and returning to the tab. On a stream failure it falls back to `GET /api/orders`. Older pages use `?before=<next_before>`. Paging never filters out active deliveries.

The list query derives the lifecycle from the database clock using the same milestones as single-order tracking. It does not lock or update every order on every poll. Only the existing single-order operations synchronize the persisted status. Cancellation still rechecks the time and owner under a row lock. One stream handles all deliveries. Numbering scans one user's order keys in creation order, which is reasonable for this simulator. At higher volume, a stored per-user sequence and incremental change events could reduce that work.

The web chat looks up order numbers from the authenticated account, then calls the existing MCP `track_order` tool for an individual order. The account-wide summary is a private read like the preference lookup. The eight public tools are unchanged. Only an owned UUID identifies a cancellation. Display numbers and the chat's last order ID are never proof of ownership. Changing the topic to tracking clears any chat approval and leaves the basket intact.

## Voice input and output

Recognition and synthesis are optional client features. The microphone starts on a user gesture, stops on cancellation or page hiding and ignores late results from an old session. Only a final transcript may update the draft. Oversized drafts are refused in full to avoid dropping a trailing allergen. The hook cannot submit a turn or approve a quote. Reading the latest public answer stops the microphone first to avoid transcription of the assistant's speech. The trade-off is device-dependent availability and accuracy.

## Follow-up decisions

The server stores the last question with the conversation version. A bare number can select a dish only immediately after a request for its option number. Otherwise Genie asks whether the number means a choice or a quantity. A new named dish or cuisine can replace a taste preference. The diet, allergens, price ceiling and delivery deadline still apply.

The selection parser reads the option number and serving count separately. It uses prices from the server's saved search results to explain budget overruns before any cart edit. Suggested replies submit ordinary text against the current conversation version. A valid choice still goes through the authenticated cart and preview tools. Only a current preview can accept an approval.

Single-dish discovery stores a result count, page offset, filters and at most three selectable rows. A page change repeats the authenticated search. Availability can change between pages. The stored count describes the last search. Selecting a dish by name requires an explicit command and a unique match on that page. The catalogue vocabulary retains both base names and variants. A unique spelling correction only initiates a read. The cart service validates the selected ID again.

A pending high-value quote exposes a boolean for the final approval step. It is derived from the stored quote so that an intervening question or page reload cannot hide the final step. Internal approval IDs stay on the server. On startup the browser validates the stored session shape and requests the profile, last turn and cart in parallel. A failed read offers a retry without resending a write.

## Release verification and trade-offs

The API exposes a short Git revision when the deployment supplies a valid commit SHA. The release script waits for the expected revision before starting authenticated tests. This catches a backend-only change when the old and new frontend bundles are identical. A health response establishes process availability. Separate tests exercise the database, streaming, the external MCP client and language interpretation.

For a stated total and serving count, search converts the stricter of the request and profile limits to a per-serving ceiling using integer division. A customer with ₹300 can spend exactly ₹300. “Under ₹300” means at most ₹299. The agent normalizes common spoken limits before requesting a structured interpretation. Unsupported wording can still require clarification. The server checks the full proposed cart again using catalogue prices.


## Multi-dish discovery and cart revisions

The meal parser uses the catalogue vocabulary to resolve two to four named dishes. It sends one authenticated MCP search per line with price priority, intersects the sets of restaurant IDs, and sums price times quantity. Only complete meals under the total ceiling are selectable. The ETA is the maximum of the line ETAs at the same restaurant. If terms resolve to the same dish ID the agent skips that combination. It does not try every pair of variants.

Meal discovery keeps a bounded list of complete offers in the per-user chat state and shows three per page. Read-only questions can compare totals and ETA without selecting an offer. A recommendation favors the fastest displayed offer within 10% of the cheapest displayed total, then the lower total. The model cannot invent dish IDs or authorize a write. A selected meal uses one versioned add_to_cart call. The primary dish and additional lines go through one locked database transaction, one aggregate policy check, one edit identifier and one version increment. Refreshing the page restores the current decision.

A named change reads the current cart. Replacements use a fresh eligible search at the same restaurant. A proposed revision stores a typed edit, the observed cart version and proposed total. Apply change checks the version and requests the edit through MCP, which checks it again under lock. Unrelated turns drop the proposal. This step never places an order. Only approval of a fresh preview can place an order, including the existing second approval above ₹2,000.

Run the release checks for the local HTTP regressions in tests/test_meals.py. The additional production smoke check in scripts/smoke_meals.py uses a fresh demo and stops before any cart write. These cases are separate from the official 40 cases.
