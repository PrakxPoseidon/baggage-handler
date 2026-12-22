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

The app uses data/relay.sqlite3 in read-only mode. Refresh rereads the database. Run `python storage.py` to verify every row against the generator. A missing database is created automatically. Existing files are preserved.

## Client demonstration

Select Demo on Overview. The Dubai to London cohort compares Sep to Dec 2026 with the same four months of 2025. Select Review partner handoff cases. Open tag 8040117515 and investigate it in chat. The $784 claim starts unassigned on a fresh copy. A different named reviewer must approve before partial or full simulated recovery. No identity verification, payments or external notifications occur.

Overview uses a separate synthetic SQLite portfolio of 120,000 bag journeys for 2025 and 2026. Its rate is incidents per 1,000 bags. Operations retains the original 14 checks and the per-passenger KPI. Do not add these two cohorts together. Portfolio activity is saved in data/portfolio.sqlite3 and remains local even in Databricks mode. Use a fresh extracted copy for a repeatable demo. The three Overview views have persistent panel settings on the same browser origin. A random port creates a new origin on restart. Use a fixed accessible PORT in .env to reuse preferences and saved investigations.

The route map uses simplified [Natural Earth land outlines](https://www.naturalearthdata.com/) and schematic arcs. Paths represent origin-destination pairs. Print / PDF uses the browser print dialog for the visible panels. The CSV includes every filtered incident. The investigation queue sorts the 100 highest outstanding balances.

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
2. Use **Seed fresh Databricks schema** or `python warehouse.py` once. This recreates the deterministic synthetic data in ten Delta tables, verifies all rows and runs the agents. It does not copy manual SQLite edits. The loader needs warehouse access and schema/table creation rights. Existing schemas are rejected. A failed run may leave a partial schema. Use `python warehouse.py --verify` for read-only verification.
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
| Custom found_report | 64 | Tag and station for exact matching |
| Custom partner_message | 1241 | BSM and BTM receipt events for partner bags |

The orchestrator in agents.py joins on baggage_item_id, flight_leg_id and ground_handler_id. register.json maps the Baggage worksheet to the reports. Transfer covers BG-01/02/04, load control BG-03, performance BG-05/13/14, handoff BG-06/07, prediction BG-08, passenger care BG-09, dispatch BG-10 and recovery BG-11/12. These are deterministic Python specialists with a fitted statistical model. No LLM account is needed.

## Validation and boundaries

Run `python -m unittest` in SQLite mode. The fixture has 1,152 closed bags and 288 open bags at four stations. The KPI uses one passenger count per closed leg. The historical cohort includes 247 affected bags and 12,604 passengers. Snapshot time is fixed in UTC. Acceptance represents inbound transfer availability. Only scans at or before each snapshot enter prediction. Missing scans fall back to the transfer MCT. Closed bags include later outcome scans for analysis. Scan history uses current flight context. The logistic model trains on simulated closed-bag snapshots at refresh. Scores and thresholds are illustrative and unvalidated. Load margin is a simplified screening signal only.

This is a loopback demo for synthetic data. Snapshot alert drafts and tracing cases are computed in memory. No notifications, partner calls, WorldTracer updates or operational decisions are executed. Real deployment requires authenticated access, event ingestion, persistent case and alert handling, model validation and airline-approved rules. The adapter reads the entire small demo schema into memory.
