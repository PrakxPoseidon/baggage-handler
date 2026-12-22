# Relay | Baggage operations

## Quick start

With Python 3.11 or newer installed, run the following commands.

```sh
git clone https://github.com/PrakxPoseidon/baggage-handler.git
cd baggage-handler
python start_relay.py
```

Keep the terminal open. Both synthetic SQLite databases are generated locally on first use. For optional model or warehouse connections, copy `.env.example` to `.env` and edit it locally. Run `python -m unittest` to verify the setup.

Open the Relay folder in VS Code. Select a Python 3.11+ interpreter and choose **Relay application** with F5, or run `python app.py`. Use the local address printed by Python. The packaged SQLite database runs offline using the Python standard library. No .env is required. The OS assigns an available port at startup. Set PORT only if you need a fixed port.

The app uses data/operations-v3.sqlite3 in read-only mode. Refresh rereads the database. Run `python storage.py` to verify every row against the generator. A missing database is created automatically. Existing files are preserved.

## Client demonstration

Select Demo on Overview. The Dubai to London cohort compares Sep to Dec 2026 with the same four months of 2025. Select Review partner handoff cases. Open tag 8040117515 and investigate it in chat. The $784 claim starts unassigned on a fresh copy. A different named reviewer must approve before partial or full simulated recovery. No identity verification, payments or external notifications occur.

Overview uses a separate synthetic SQLite portfolio of 120,000 bag journeys for 2025 and 2026. Its rate is incidents per 1,000 bags. Operations retains the original 14 checks and the per-passenger KPI. Do not add these two cohorts together. Portfolio activity is saved in data/portfolio.sqlite3 and remains local even in Databricks mode. Use a fresh extracted copy for a repeatable demo. The three Overview views have persistent panel settings on the same browser origin. A random port creates a new origin on restart. Use a fixed accessible PORT in .env to reuse preferences and saved investigations.

The route map uses simplified [Natural Earth land outlines](https://www.naturalearthdata.com/) and schematic arcs. Paths represent origin-destination pairs. Print / PDF uses the browser print dialog for the visible panels. The CSV includes every filtered incident. The investigation queue sorts the 100 highest outstanding balances.

## Connect Grok and Gemini

Double-click Setup AI.cmd or run `python setup_ai.py`. Sign in at the official [xAI console](https://console.x.ai/team/default/api-keys) and [Google AI Studio](https://aistudio.google.com/apikey) in your own accounts. Enter each key at the hidden prompt in the terminal. Press Enter to skip either. Only working keys are saved in the ignored local .env. Each check sends one small request and may consume paid quota. Restart Relay and select **Grok then Gemini**. The app tries xAI first, then Google, then local reports. Use the individual Grok or Gemini selection to limit requests to one provider. Groq is a separate provider.

Manual settings are LLM_PROVIDER=grok_gemini, XAI_API_KEY, GROK_MODEL, GEMINI_API_KEY and GEMINI_MODEL. Run `python setup_ai.py --check` to test both. Use a private computer and never commit .env. Existing system variables override file settings.

## Browser chat

Run `python start_relay.py` or double-click Start Relay.cmd on Windows. Leave the server window open. Use the address it prints. Static file previews cannot connect to the database. Use Retry after the server is available again.

Operations and Agent chat share station, destination and simulation filters. A moving dot indicates the report specialist associated with a selection or answer. Local mode uses report templates. For optional model answers edit .env, set LLM_PROVIDER to gemini with GEMINI_API_KEY or grok with XAI_API_KEY and restart. Model IDs are configurable. Configured providers receive your question, recent turns and selected synthetic report excerpts. Keep credentials local. New chat resets the current conversation. Clear saved results removes the six recent investigations from browser storage. Use the model picker or set LLM_PROVIDER=auto for Groq with Gemini fallback. Configure GROQ_API_KEY and GEMINI_API_KEY locally. Earlier Grok support remains optional. Historical analytics are deterministic. Current report routing can use an optional model. Parallel retrieval and synthesis emit execution events. No arbitrary model-generated SQL is executed.

## Agents

The browser calls app.py, which reads one consistent SQLite snapshot and calls agents.orchestrate. Eight Python specialists implement the 14 reports. Select a tag in Priority queue for scan history and partner evidence. Simulate a flight cancellation to rescore its bags. Reset clears that scenario. CSV exports the filtered primary table.

For conversational questions in VS Code with Copilot Chat and custom agent support, select **Relay**. The eight specialists in .github/agents run the same reporting CLI. Try "Which DEL bags need immediate attention and what are the main causes?" The editor requires its own AI access and terminal permissions. Browser reports work independently.

- `python report.py 10 --station DEL` lists priority bags
- `python report.py 8 --tag 7120001240` inspects an individual transfer
- `python report.py 14` reports mishandled bags per 1,000 passengers

## Databricks later

1. Install `python -m pip install -r requirements.txt` and copy .env.example to .env. Enter the SQL warehouse hostname and HTTP path, workspace token, existing catalog and unused schema name. Keep .env private.
2. Use **Seed fresh Databricks schema** or `python warehouse.py` once. This recreates the deterministic synthetic data in twelve Delta tables, verifies all rows and runs the agents. It does not copy manual SQLite edits. The loader needs warehouse access and schema/table creation rights. Existing schemas are rejected. A failed run may leave a partial schema. Use `python warehouse.py --verify` for read-only verification.
3. Set RELAY_SOURCE=databricks in .env and restart. The UI and CLI use the same source. Use RELAY_SOURCE=sqlite to return. Environment variables override .env. Avoid sharing the application outside loopback.

## Data contract

The generator adapts timing distributions and the connection probability curve from [Airport Digital Twin](https://github.com/LaurentPRAT-DB/databricks-airport-digital-twin/blob/71488ae5f22e7de5003d58a4cca7581e6ad56412/src/ingestion/baggage_generator.py). See TWIN-LICENSE.txt. The 12 transfer bags per leg represent a sample. Passenger totals cover the flights. All 14,404 rows are synthetic.


[Airlines v1 ECM source](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/blob/f6734437e97aa4e0a90d4271a0aeea3865bfca78/data-models/airlines/v1/ecm/docs/airlines_model_v1_ecm.csv). model.json retains selected column names and types in a single schema. Use with Databricks under LICENSE.md and NOTICE.md.

| Source | Rows | Purpose |
| --- | ---: | --- |
| airport.baggage_item | 1440 | Tag, acceptance, screening and outbound leg |
| airport.baggage_scan | 9482 | Ordered events and minimum connection time |
| airport.baggage_irregularity | 247 | One incident per affected bag, cause and compensation |
| airport.ground_handler | 3 | Handler lookup |
| flight.flight_leg | 120 | Route, departure estimate and status |
| flight.weight_balance | 120 | One load forecast and passenger count per leg |
| Custom transfer_context | 1440 | One row per bag with partner, shift, handler, change flags, snapshot and synthetic recipient |
| Custom delivery | 247 | USD delivery per affected bag |
| Custom found_report | 95 | Tag, flight, timestamp and bag attributes |
| Custom transfer_manifest | 1320 | Transfer passenger journey and checked bag count |
| Custom expense_claim | 247 | Interim expenses, verification and SDR review inputs |
| Custom partner_message | 1241 | BSM and BTM receipt events for partner bags |

The orchestrator in agents.py joins on baggage_item_id, flight_leg_id and ground_handler_id. register.json maps the Baggage worksheet to the reports. Transfer covers BG-01/02/04, load control BG-03, performance BG-05/13/14, handoff BG-06/07, prediction BG-08, passenger care BG-09, dispatch BG-10 and recovery BG-11/12. These are deterministic Python specialists with a fitted statistical model. No LLM account is needed.

## Operational checks and local data

Run `python -m unittest` for the 14 scenario tests and integration suite. Run `python storage.py` to compare all 16,002 operational rows against the seed. The previous relay.sqlite3 is preserved. The new schema starts in its own database. Use a fresh Databricks schema, e.g. relay_demo_v3, when loading this version. Existing warehouse schemas are never replaced. The local server watches the SQLite source every three seconds. The UI polls reports every minute or on Refresh. Databricks snapshots refresh on demand. Simulated cancellations do not write new alerts or cases.

### Reading the reports

- BG-01 to BG-04 compare planned and updated departures with connection requirements, detect scan gaps, flag low spare weight and handle flight changes. Demo targets are 10 minutes to screening, 20 to sorting, 25 to transfer and a 20-minute inactive interval outside planned holds. Loading is checked at departure. The synthetic flight duration is five hours. The closed audit checks unloading and carousel receipt separately. These local thresholds supplement [IATA tracking guidance](https://www.iata.org/en/programs/ops-infra/baggage/baggage-tracking). They are not compliance certification or safe loading limits.
- BG-05 to BG-07 rank shifts by incident percentage, check BSM at drop and BTM within five minutes under the demo policy, and flag holds until released.
- BG-08 trains a logistic model on 912 synthetic bags, with each bag weighted equally across drop, scans and snapshot. The 240 most recent closed bags are held out by day. The snapshot and drop metrics use the raw 25% threshold. Dispatch adds business overrides. The data are intentionally risk-enriched. Use the model only for demonstration. Real-world deployment requires airline outcomes and independent calibration.
- BG-09 and BG-10 use the local inbox and dispatch queue. Select a tag to choose delivery or pickup. A notification is stored once per synthetic journey tag. The original 120,000-journey portfolio uses separate tags.
- BG-11 adds compensation, interim expenses and delivery in USD. Receipt exceptions go to manual review. For the synthetic applicable journeys, the review reference is 1,519 SDR per passenger from 28 December 2024 under [ICAO's revised limits](https://www.icao.int/news/international-air-travel-liability-limits-set-increase-enhancing-customer-compensation-0). The example USD 1.35 per SDR is a scenario assumption. Delivery costs are separate from the passenger reference check. Costs are never truncated and the app does not determine entitlement. Applicability, special declarations, policy exceptions and conversion dates need professional review.
- BG-12 stores tracing cases, matches unique tags with consistent attributes, and proposes untagged candidates using flight, brand, style, colour and time. Ambiguous matches require review. Enter a reviewer, verify identity and then record a return, or escalate. User-entered names are not authenticated identities.
- BG-13 attributes each first recorded damage or pilferage observation to a handling point and its previous custody point, without assigning blame.
- BG-14 uses distinct passenger journeys with closed transfer bags. The fixture covers 1,152 bags for 1,056 passenger journeys, with 247 distinct affected bags. This rate is for the stress-test cohort only. The 12,604 flight-wide passenger count is excluded. Overview uses a separate historical rate per 1,000 bags.

### Integration boundary

data/workflow.sqlite3 is a local ledger. The app does not send emails, issue payments or submit claims. Each event is also staged in a durable outbox. `python bridge.py alerts` and `python bridge.py tracing` show pending batch sizes. The optional --send switch is for explicitly approved HTTPS middleware only. It posts JSON with id, event and payload, a bearer token and Idempotency-Key. The receiver must deduplicate retries. HTTP 2xx indicates acceptance by the bridge, not a passenger read receipt or a verified WorldTracer update. Provision and test your own messaging and SITA integration before using live systems. Do not forward the synthetic queue to production.
