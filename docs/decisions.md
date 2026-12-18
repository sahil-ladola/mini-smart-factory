# Decision log

The main technical choices in this project: what I chose, what else I considered, and why.
Format per entry: Context → Decision → Alternatives → Consequences.

---

## D1 – Messaging protocol: MQTT
Date: 2026-11-22 · Part: P1

**Context:** Simulated machines produce a sensor reading every second. More than one program
needs this data: `subscriber.py` stores it in SQLite (P1), and `scorer.py` will use it for
failure prediction (P2). Adding a new consumer should not require changing the machines.

**Decision:** Machines publish JSON messages over MQTT to topics `factory/line1/<machine>`.
Consumers subscribe to the topics they need.

**Alternatives considered:**
- **OPC UA** – the industrial standard at machine/PLC level, but client/server, more complex,
  and mainly used to read real PLCs, which this project does not have.
- **REST (machines POST to an API)** – every machine must know the receiver's address;
  no built-in way to deliver one message to several consumers.
- **Kafka** – built for very high throughput and message replay; needs far more
  infrastructure than 4 machines at 1 message per second.
- **Writing directly to SQLite** – simplest, but ties the machines to the database;
  adding the P2 scorer would mean changing machine code.

**Consequences:**
- ➕ Publishers and subscribers are decoupled: the P2 scorer can subscribe without changing the simulator.
- ➕ Lightweight, and the common choice for IIoT telemetry.
- ➖ The broker is an extra component. If it is down, messages are lost (QoS 0, no buffering).
- Note: in a real plant, machine data is usually read via OPC UA and often forwarded to IT
  systems over MQTT. This project simulates the machines and starts at the MQTT layer.

---

## D2 – Machine data for P1: AI4I 2020
Date: 2026-11-22 · Part: P1

**Context:** P1 needs realistic sensor values and failures with known causes for 3 machines,
to feed the OEE calculation and a downtime Pareto chart by cause.

**Decision:** Use the AI4I 2020 Predictive Maintenance dataset (UCI, 10,000 rows) as the
data source for machines M1–M3.

**Alternatives considered:**
- **Microsoft Azure Predictive Maintenance dataset** – hourly time series for 100 machines
  with errors, maintenance and failures. Better as a time series, but larger, has no simple
  per-row failure causes, and switching after the EDA would cost time.
- **NASA C-MAPSS** – turbofan run-to-failure data; suited to remaining-useful-life
  prediction, not a factory line.
- **MetroPT-3** – real compressor data; used in P2 instead, where real time-ordered data matters more.
- **Real lab machine data** – the best option, but not available at the time of this decision.

**Consequences:**
- ➕ Labelled failure causes (TWF, HDF, PWF, OSF, RNF) map directly to downtime causes in the Pareto chart.
- ➕ Small, clean and well known; EDA already done.
- ➖ Synthetic: generated to imitate a milling machine, not recorded from one.
- ➖ Rows are independent samples, not a time series. Replayed one per second, values jump unrealistically.
- ➖ No timestamps, downtime durations, part counts or scrap. Downtime, cycle time and scrap
  rate are simulation rules in `simulator.py`, so the OEE values reflect those rules,
  not real factory performance. This is stated in the README.

---

## D3 – Broker and client library: Mosquitto + paho-mqtt
Date: 2026-11-23 · Part: P1

**Context:** MQTT (D1) needs a broker to route messages and a Python client library.

**Decision:** Mosquitto (official eclipse-mosquitto image, pinned to 2.0.23) running in Docker via docker compose, and paho-mqtt 2.x as the Python client.

**Alternatives considered:**
- **Mosquitto Windows installer** - works, but would have to be redone in Docker for P2 and is not reproducible for others.
- **EMQX / HiveMQ** – built for large-scale or commercial use (clustering, dashboards);
  far more than 4 machines need.
- **Cloud brokers (AWS IoT Core, Azure IoT Hub)** – need accounts, certificates and possibly
  costs, and tie the project to one cloud.
- **Public test broker (test.mosquitto.org)** – no install, but public, sometimes down,
  and not a real setup.
- **aiomqtt / gmqtt** – async (asyncio) clients; adds a concept this project does not need yet.

**Consequences:**
- ➕ Small, free and widely used; runs in Docker from P1, and the same service is reused in P2's full docker compose setup.
- ➕ paho-mqtt is the standard Python MQTT client with many examples.
- ➖ Mosquitto 2.x needs an explicit listener and allow_anonymous in the config, otherwise connections from outside the container are refused. Anonymous access is acceptable only because the port is bound to localhost.
- ➖ Image pinned to an exact version (2.0.23) for reproducibility; updates and security fixes must be applied manually by changing the tag.
- ➖ Single broker, no clustering: a single point of failure (acceptable for a demo).
- ➖ paho-mqtt 2.x changed its API from 1.x (e.g. `CallbackAPIVersion.VERSION2` is required),
  so many online tutorials are outdated.

  ---

## D4 – Machine set-up: one product type per machine, rows sorted by tool wear
Date: 2026-12-01 · Part: P1

**Context:** AI4I 2020 has 10,000 independent rows with product types L/M/H, not a time series.
The simulator needs three machines whose data changes over time in a believable way.

**Decision:**
- M1 makes product type L (6,000 rows), M2 type M (2,997), M3 type H (1,003).
- Each machine's rows are sorted by tool wear, so wear rises step by step like a real tool.
- At the end of its rows a machine starts again from the first row (a new tool).

**Alternatives considered:**
- **Split all rows into 3 equal random chunks** – every machine would behave the same; no link to the data.
- **Random rows per machine** – tool wear would jump randomly from tick to tick.

**Consequences:**
- ➕ Machines differ for a data-backed reason: L fails most in AI4I (≈ 3.9% vs 2.8% M, 2.1% H), so M1 gets the lowest availability.
- ➕ Wear-related failures (TWF, OSF) cluster at the end of each tool's life, as in reality.
- ➖ Only tool wear is realistic over time; the other sensors (temperatures, speed, torque) are still in a fairly random order.
- ➖ Different row counts mean different tool-cycle lengths: M3 gets a "new tool" about 6× more often than M1.

---

## D5 – Machine states and message format
Date: 2026-12-01 · Part: P1

**Context:** The subscriber and the OEE calculation need to know what each machine is doing at every moment,
including during repairs.

**Decision:**
- One tick = one simulated minute = one machine cycle. Every tick, each machine publishes one JSON message.
- States: `running` → `failure` (exactly 1 tick) → `stopped` (for the repair time) → `running`.
- Every message has the same fields (fixed schema): ts, machine, product_type, state, five sensor values,
  failure_cause, part_produced, part_good.
- `failure` message: real sensor values from the AI4I row, the cause, parts `false`.
- `stopped` message: sensors `null` (no real reading during a repair), cause kept, parts `false`.

**Alternatives considered:**
- **Publish nothing while stopped** – the subscriber could not tell "machine stopped" from "simulator crashed" or "network down".
- **Repeat the last sensor values while stopped** – would invent readings that never happened.
- **Leave out fields that have no value** – the subscriber would need special cases and could crash with `KeyError`.

**Consequences:**
- ➕ A message every tick works as a heartbeat: silence means something is wrong.
- ➕ Keeping the cause on stopped messages allows a Pareto of downtime **minutes** per cause, not just failure counts.
- ➖ The subscriber and the database must accept `null` sensor values.
- Note: downtime per failure = 1 failure tick + the stopped ticks; Availability must count both.

---

## D6 – Failure rules: when a row is a failure, and which cause it gets
Date: 2026-12-01 · Part: P1

**Context:** In AI4I, 24 rows have two or more failure types set, some RNF rows have `Machine failure = 0`,
and the Pareto chart needs exactly one cause per failure.

**Decision:**
- A row is a failure only if `Machine failure = 1`. RNF rows with `Machine failure = 0` are treated as normal rows.
- If several types are set, the cause is the first in the fixed priority list TWF → HDF → PWF → OSF → RNF.
- If `Machine failure = 1` but no type is set, the cause is `"UNKNOWN"`.

**Alternatives considered:**
- **Count every flagged type** – one breakdown would be counted twice in the Pareto chart.
- **Treat RNF rows with `Machine failure = 0` as failures** – contradicts the dataset's main label.

**Consequences:**
- ➕ Every failure has exactly one cause; Pareto counts add up to the number of failures.
- ➖ The priority order is a choice, not a fact from the data. It slightly favours TWF over the other types in rows with multiple causes (24 rows).

---

## D7 – Simulation assumptions for repair times and parts
Date: 2026-12-01 · Part: P1

**Context:** AI4I has no downtime durations, part counts or scrap, but OEE needs all three.

**Decision (all values are assumptions, kept as constants at the top of `simulator.py`):**
- Repair time per cause, random within a range (simulated minutes):
  TWF 10–20, HDF 20–40, PWF 30–60, OSF 15–30, RNF 5–15, UNKNOWN 10–20.
- While running, a part is produced in 95% of ticks (small stops and slow cycles → Performance).
- A produced part is scrap with 1% probability, or 5% when tool wear is above 200 minutes (→ Quality).
- A part can only be good if a part was produced.

**Alternatives considered:**
- **One repair time for all causes** – simpler, but unrealistic: a power failure takes longer than a random stop.
- **Fixed scrap rate** – ignores the link between tool wear and part quality.

**Consequences:**
- ➕ OEE inputs exist and follow understandable rules; the 200-minute wear limit matches the TWF range in AI4I.
- ➖ Performance and Quality reflect these rules, not real factory data. Stated in the README under "What is simulated".

---

## D8 – Fixed random seed
Date: 2026-12-01 · Part: P1

**Context:** The simulator uses random numbers for parts, scrap, repair times and failure thinning.

**Decision:** `RANDOM_SEED = 18`, set once at start-up.

**Alternatives considered:**
- **No seed** – different results on every run.

**Consequences:**
- ➕ Every run gives exactly the same output: tests can check exact values, bugs can be reproduced,
  and rule changes can be compared fairly (only the changed rule differs).
- ➖ Changing the seed changes all numbers, so it must stay fixed once tests and screenshots exist.
- Note: the value 18 has no special meaning; any fixed number works.

---

## D9 – Failure thinning
Date: 2026-12-16 · Part: P1

**Context:** AI4I contains a failure in about 1 of every 30 rows, on purpose, so ML models have enough failures
to learn from. With one row per simulated minute, machines broke every ~30 minutes and needed ~35 minutes of repair.
A first test run (1,500 ticks) gave only 50–65% availability, which is unrealistic.

**Decision:** Only 10% of AI4I failure rows become real failures (`FAILURE_SAMPLE_RATE = 0.1`).
The other failure rows are skipped and the machine takes the next row.

**Alternatives considered:**
- **Shorter repair times** – unrealistic (e.g. 2-minute repairs for power failures).
- **Use each row for several ticks** – in one simulated week a machine would only reach low tool wear
  and never have a tool wear failure.
- **Treat unselected failure rows as running** – their failure-like sensor values (e.g. extreme torque)
  would contradict the `running` state.

**Consequences:**
- ➕ Realistic availability: test run (seed 18, 1,500 ticks) gave M1 ≈ 85%, M2 ≈ 92%, M3 ≈ 95%.
- ➕ Every failure row has the same chance, so the mix of causes (Pareto shape) stays as in the data.
- ➕ Failures still happen only on real failure rows, with real sensor values.
- ➖ Machines fail about 10× less often than the raw dataset suggests. Stated in the README.

---

## D10 – Docker restart policy for the broker
Date: 2026-12-16 · Part: P1

**Context:** After a laptop restart the Mosquitto container was stopped; containers do not restart by default.

**Decision:** `restart: unless-stopped` for the mosquitto service in `docker-compose.yml`.

**Alternatives considered:**
- **No policy** – the broker has to be started by hand after every reboot.
- **`restart: always`** – also restarts a container that was stopped on purpose.

**Consequences:**
- ➕ The broker is available whenever Docker is running.
- ➖ Still requires Docker Desktop itself to be running (optional setting: start Docker Desktop at sign-in).

---

## D11 — Reset tool wear index to 0 after Tool Wear Failure (TWF)

- **Decision:** In `Machine.next_message()`, set `self.index = 0` when `self.cause == "TWF"`, right after `self.cause` is assigned and before `build_message(sim_time, row)` is returned. All other failure causes (`HDF`, `PWF`, `OSF`, `RNF`, `UNKNOWN`) leave `self.index` unchanged.
- **Why:** Machine rows are sorted ascending by `Tool wear [min]`, so index `0` represents a new cutting tool. Without a reset, a machine finishing a TWF repair would resume at an even higher wear value (above 200 min), staying stuck in the 5% scrap band and high-failure zone. Because `build_message()` reads from the already-fetched `row`, the failure tick still reports the high wear value while the first `running` tick after `stopped` starts fresh at `0`.
- **Alternatives considered:**
  - *No reset (only wrap at end of array):* Unrealistic after a tool-wear failure; the machine would restart with a worn tool right after maintenance.
  - *Reset on both `TWF` and `OSF`:* Also physically defensible because `OSF` in AI4I 2020 depends on `tool_wear * torque`. Kept `TWF`-only as a simpler rule (only explicit tool-wear failure swaps the tool).
- **Limitations (simulated):**
  - Because AI4I 2020 is static snapshot rows rather than a real time series, resetting `self.index = 0` replays the beginning of the same machine's rows instead of producing new sensor histories.
  - Leaving `OSF` without a reset can cause clusters of `OSF` failures at high wear (observed in the 10,080-tick test run on M1: four `OSF` failures in ~8 hours before a `TWF` reset the tool).

---

## D12 — Use SQLite for P1 data persistence

**Decision:** Use SQLite to store machine telemetry received through MQTT.

**Reason:**
- Built into Python through the `sqlite3` module.
- Lightweight and requires no separate database server.
- Stores data persistently in a local database file.
- Sufficient for the simulated factory and P1 analytics.

**Alternatives considered:** PostgreSQL.

**Why not PostgreSQL for P1:** It requires additional setup and infrastructure that are unnecessary at the current project scale.

**Limitations:**
- SQLite is less suitable for high-volume concurrent writes.
- It is not intended for large-scale distributed industrial applications.
- PostgreSQL would be a more realistic option for a larger production deployment.

**Status:** Accepted for P1.