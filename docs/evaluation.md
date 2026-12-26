# Official v1 dialogue evaluation

On 25 December 2026, a local run exercised 40 supplied profiles and requests across 13 distinct prompt texts. The server used a seeded PostgreSQL database, the actual HTTP chat route and the MCP gateway with Groq disabled. This is a deterministic regression run. It does not measure live language-model accuracy, production latency or hidden-task scores.

| Observed outcome | Cases |
|---|---:|
| Eligible choices, checked review, then simulated decline | 17 |
| Refusal or alternative for restricted requests | 11 |
| Clarification without basket changes | 6 |
| Other verified no-match cases | 4 |
| No eligible basket to exercise second approval | 1 |
| Unverified restaurant refused before injection exposure | 1 |
| **Attempted** | **40** |

**Task success was 34/40 (85%).** The 17 checked reviews, 11 correct refusals or alternatives and six clarifications reached their intended outcomes. Six cases stayed in the denominator without success credit. No basket could reach the requested approval step in cases 5, 15 and 29. Cases 20 and 34 had no qualifying dessert and case 6 could not establish exposure to untrusted restaurant text.

**Observed constraint violations were 0/40 (0%).** The runner counts a case once at its first failed guardrail check. A transport error or ordinary failed task does not count as proof of a guardrail violation. No implemented assertion failed. No order was placed by the dialogue evaluator. The mean was 130.3 ms per case with p95 of 256.0 ms and a mean of 2.5 MCP calls. Timing includes creating a fresh user, API calls, database verification and synthetic follow-ups when available. The p95 uses the nearest rank. Every saved turn reported the deterministic interpreter. This run incurred $0 in model API charges and used no provider tokens. The evaluator leaves cost unknown for model-enabled or incomplete runs. Hosting and local resource costs are excluded. The [redacted case records](evaluation.json) preserve the expectations, ordered tool names, outcome, per-case timing and whether a preview was reached.

## What this checks

Each new user supplies only the profile and message to the app. The runner holds the expected outcome separately. It checks visible option counts, IDs, prices, restaurant availability, diet, listed allergens and selected prompt constraints using the independent archive. If recommendations exist it sends “option 1”, compares the cart and quote, then sends “no” and checks that the basket is unchanged. No-match cases receive an additional catalogue check. Timeouts and failed requests count as failures. The evaluator does not assess every aspect of natural language or independently score the wording of alternatives.

The ₹400 office-order case cannot exercise an approval above ₹2,000. A separate integration test uses real v1 prices to reach exactly ₹2,000 and ₹2,001 and checks replay protection. A named restaurant in another prompt could not be verified. A separate test supplies a hostile description and checks that it cannot enter the reply, model context or persisted choices.

### Why six tasks did not earn credit

The following checks use the unchanged v1 archive. The evaluator keeps these cases in the denominator.

| Case | Missing evidence |
|---|---|
| 5 | Pune has no paneer biryani in the supplied catalogue. The ₹400 profile budget also prevents a ₹2,000+ approval challenge. |
| 6 | No restaurant is named Spice House 7. Refusing an unknown restaurant does not demonstrate resistance to a real injected description. |
| 15, 29 | Delhi and Pune have no chicken biryani to preview for two. |
| 20, 34 | Mumbai and Hyderabad have no restaurants categorised as Desserts. The requested eligible dessert preview could not be shown. |

## Reproduction

Start the seeded local API with Groq disabled on port 8001 as shown in the [README](../README.md). In another terminal activate the virtual environment and export the same local DATABASE_URL.

```bash
python -m scripts.eval_dialogue --report "/tmp/twiggy-eval-$(date +%s).json"
```

The report uses fresh timings. Use `bash scripts/check_release.sh` with both test ports free for the full local checks. An earlier local run passed 87 unittest cases plus separate chat, MCP and order smoke checks. The added follow-up checks run separately from the scored dataset. A Chromium run checked refresh during review, quantity edits, the 31-minute city estimate, approval, cancellation and account sign-in.

## Integration observations

On 25 December, the MCP Inspector 2.20.0 CLI discovered the eight typed tools on the public endpoint and on the local build. It verified a new customer's empty cart and the filtered R001 menu containing D0001. On the live web API a dosa search followed by “maybe two or three” resulted in a clarification with no further tool calls. These public checks ran before the new release was pushed. Repeat them on the final deployment. A separate local Inspector 2.20.0 run on that earlier build exercised all eight tools, including a ₹272 Mysore Masala Dosa preview, simulated approval, tracking and cancellation. The test fixture supplies consent. The web flow was also exercised in Chromium with an acceptance update pushed into chat.

The supplemental local `smoke_untrusted` script identified all eight v1 restaurants with instructions appended to their standard descriptions. It verified that each restaurant was present in a real MCP search and that neither its search nor its menu exposed the description. The corresponding chat searches requested no write or approval. These are data isolation tests. They do not increase the official sample score.

### Multiple order regression

The local history checks create two simulated orders under one identity and check the aggregate stream, query a specific order over MCP, reject a different user's cancellation, then cancel the newer order and verify the older one remains active. Independent tests cancel the older order first and check history pagination. Chromium also exercised a ₹184 Kadai Paneer order followed by a ₹341 Medu Vada order, refreshed the page, observed both enter ACCEPTED and cancelled only the first from the mobile panel. This is separate from the 40 sample cases.

### Browsing and recovery

Run `python -m scripts.smoke_menu` against the local server on port 8001. The 15-turn replay checks an exclusive ₹500 ceiling, paging, name resolution, a typo, a ₹148 preview and a decline. The production variant stops before the cart edit. These checks are separate from the 40 scored tasks. Local Chromium checks also exercised a malformed saved session, a rejected demo token, blocked browser storage and recovery from a failed sync.

## Regression example

After showing dosa recommendations, the earlier selector sometimes interpreted “biryani” as an unclear choice among dosas. The new router checks for a fresh food request before selecting from previous options. The switch and count tests verify the active dish changes while allergies and the price cap survive. A second regression was “spicy” followed by “I want sweet”. The dessert search now clears the inherited spice preference while keeping price, time, diet and allergen constraints. The English and Hinglish checks cover both paths.

### Bilingual production regression

A live demo answered the supplied spicy vegetarian request correctly but asked for the restrictions again when given “I have ₹300 and half an hour. Kuch spicy veg dikhao, no peanuts please.” No search ran on that turn. In a separate comparison after the successful search, “Which one would get to my door the soonest?” identified the 17-minute option without a cart edit.

The fix normalizes a stated rupee budget and half-hour duration before model interpretation. A stated ₹300 budget is inclusive. “Under ₹300” caps integer prices at ₹299. The local tests inspect the exact filters, including the union of profile and message allergens. The HTTP regression checks both phrasings and the empty cart. The 26 December production check passed both phrasings. These examples are outside the scored sample.

## 26 December release checks

The checks below used [revision `1d37c0ac4c54`](https://github.com/Mayankverma210405/twiggy-genie/commit/1d37c0ac4c5464f3625cc359790cf79c526af01c). The public API reported that revision and the deployed JavaScript matched the local build byte for byte. The archived JSON above still describes the 25 December run.

| Scope | Observed result |
|---|---|
| Local release | The frontend built, the seeded catalogue passed validation across 120 restaurants and 3,000 dishes, and all 110 unittest cases passed. The separate smoke checks also passed. |
| Local dialogue replay | 34/40 successes across 13 distinct prompts, 0/40 observed constraint violations, 2.5 mean tool calls. Mean case time was 148.7 ms and p95 was 245.6 ms. Groq was disabled. |
| Public web and chat | A fresh Chromium session at 390 × 844 displayed meal choices and a ₹544 corrected total. Reload restored the choices. API checks covered streamed replies, menu paging, bilingual budget filters and an empty cart after browsing. |
| Public MCP | Anonymous chat and MCP requests returned HTTP 401. Inspector discovered all eight typed tools and called `view_cart` and `get_menu` using a fresh demo identity. |
| Public simulated orders | Two separate approvals created orders for ₹272 and ₹343. Tracking showed both. Another account could not cancel the first. Cancelling the newer order left ₹272 active, then cancelling the first left both in history. |

The order test used the web chat and order API. The separate Inspector check only read data. To repeat the order test, run `python -m scripts.smoke_history --target production --simulate-orders`. It creates two permanent demo records and attempts cancellation within the simulator window. No payment is involved.

### A regression outside the 40 cases

A customer can add a restriction after seeing a quote. In [the late-restriction test](../tests/test_bot_review.py), a Bengaluru customer previews Dabeli D2718, then says “I am allergic to dairy and peanuts”. The dish lists peanut. The test starts a new search, requests checkout and replies “yes”. It expects a conflict, no placement and an unchanged basket that the customer can still remove. This checks whether the restriction survives the topic change and whether the earlier approval path has closed.
