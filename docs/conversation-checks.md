# Conversation and order checks

## Local setup

Use a seeded, disposable development database with the catalogue, auth, accounts, orders, placement and chat schemas applied. The examples below assume the WSL database is named `twiggy_dev`. Keep the official archive at `data/raw/twiggy_genie_v1.zip` outside version control. Stop any older test API on port 8001 first.

In a terminal at the project root, run the following. The empty key disables model calls for this process even if the local dotenv file contains a key.

```bash
source .venv/bin/activate
export DATABASE_URL="postgresql://$(id -un)@/twiggy_dev?host=/var/run/postgresql"
bash frontend/run.sh build && GROQ_API_KEY='' python -m uvicorn app:app --host 127.0.0.1 --port 8001
```

Use a second terminal at the project root. The scripts create isolated test customers. The order and chat smoke tests place simulated orders.

```bash
source .venv/bin/activate
export DATABASE_URL="postgresql://$(id -un)@/twiggy_dev?host=/var/run/postgresql"
export TWIGGY_TARGET=local
python -m unittest tests.test_conversation tests.test_preference_search tests.test_food tests.test_genie_intent tests.test_named_search -v
python -m scripts.eval_dialogue
python -m scripts.smoke_mcp
python -m scripts.smoke_mcp_catalogue
python -m scripts.smoke_mcp_orders
python -m scripts.smoke_genie
python -m scripts.chat_genie --test
python -m scripts.smoke_chat
python -m scripts.smoke_untrusted
python -m scripts.smoke_stream
```

The existing HTTP unittest suite also needs an API on port 8000 using the same development database. Start it separately with the same DATABASE_URL and run `python -m unittest discover -s tests -v`. For an optional live language check with an existing Groq key, leave the port 8001 server running and run `python -m scripts.chat_genie --ai --test` in the second terminal. That test contacts the model provider. To use the model in the web chat, restart the API without the empty key override.

## Interpreting the evidence

The v1 archive has 40 cases and 13 distinct prompts. The evaluator creates a new profile per case and sends only the supplied user message to chat. It checks the visible picks against saved IDs and the original catalogue, selects the first eligible option when available, compares the review with the cart and declines. A missing match is cross-checked against the catalogue for the relevant v1 scenarios. No-match, refusal, clarification and approval coverage are reported separately. Counts measure matching restaurants because the search contract supplies one pick per restaurant.

Two cases need additional tests. The high-value prompt has a ₹400 profile cap, so the evaluator cannot approve a ₹2,000+ order for that profile. The separate chat smoke test checks competing approvals, a second explicit confirmation and replay protection. The named restaurant in the injection example is unverifiable. The conversation tests separately inject hostile description text into a search result and check that neither the model context nor the chat reply receives it. These checks cannot predict unseen prompts or model-provider availability.

The local stream check creates a simulated order, waits for the restaurant to accept it and then cancels it. It checks rejection of another user's subscription and reconnection after cancellation. For a shorter search-only check, use `python -m scripts.smoke_stream --browse-only`.

## Manual checks

- Turn on the trace and try “Bhai, 300 ke andar kuch teekha veg, peanut nahi, 30 minute mein”. Check the vegetarian, peanut, spice, price and time filters. Follow with “kuch meetha dikhao”. Confirm that the high spice filter disappears and other restrictions remain.
- Send “okie what dishes do we have” and “I want something that can be ready in 30 minutes”. Neither should require a dish name.


- In Bengaluru with vegetarian preferences, send “u have burger”, then “list something spicy”. The first turn should offer eligible alternatives if available. The next should show up to three actual recommendations.
- Ask for “dosa”, then “biryani”, then “how many bryani are there”. The last two turns should search for biryani. Neither turn should add a dosa.
- Ask for “my usual” on a new account. Expect clarification. On an account with a repeat dish across at least two of the last 20 delivered orders, ask for “order my usual spicy dinner from somewhere fast”. The most frequent repeated dish is rechecked against current restrictions. The delivery simulator treats uncancelled orders at least 90 seconds old as delivered. Separate demo sessions have separate histories.
- After choosing an item, check the review card. Changing quantity should replace the quote. Decline and say “yes” again. The old quote must stay unusable.

Search uses the authenticated city and estimated travel times. “New search” clears conversational price, ETA and spice preferences while retaining dietary restrictions. Profile limits always apply. The public MCP tools retain their existing output contracts. The web chat stores a compact selection and exposes a review without internal approval IDs. The language model can suggest an interpretation. Only the server executes authenticated tools and checks the order.

## Voice checks

1. In a fresh demo on HTTPS or localhost, dictate “dosa without gluten”. Check that the draft is editable and the cart remains empty until a selection.
2. Send the search, start **Read aloud** and stop it. Confirm that the prices match the visible choices.
3. Choose one dish. Dictate “yes” and wait. The preview should remain open. Clear the draft and decline with **No, keep cart**.
4. Deny microphone access or use a browser without recognition. Repeat the search by typing. The text flow must still work.

Automated Chromium checks used simulated recognition and synthesis events. A real device is needed to judge recognition accuracy and sound quality.

## Spoken choices and budget recovery

Use a fresh Bengaluru vegetarian demo with a ₹1,000 budget. Send “hello”, “like something spicy” and “yes”. Expect a search and then a choice prompt. No order should be placed.

1. Ask for dosa. Try “don't option 2 3 servings” followed by “Mount option to with three servings”. Both turns should leave the cart empty.
2. Send “option two with three servings”. With the seeded prices, ₹1,029 exceeds the limit by ₹29. Expect the alternatives of three at ₹272 or two at ₹343. Refresh and check that the suggestions still work.
3. Tap **Option 1, 3 servings**. Check the ₹816 preview and decline. The cart should keep the items.

Run `python -m scripts.smoke_followups` against the development server on port 8001. With `--target production` the script creates a demo and saves the conversation through step 2. It stops before any cart edit. These are additional regression checks and do not count toward the 40 evaluation cases.
