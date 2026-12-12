# TlönX

> *"The metaphysicians of Tlön do not seek for the truth or even for verisimilitude, but rather for the astounding."* — J. L. Borges, *Tlön, Uqbar, Orbis Tertius*

TlönX is an exchange I'm building from first principles to train engineering judgement. The end goal is a deterministic matching engine, accounts and risk, a replayable journal, call auctions, a market simulator, and experiments that test market-microstructure theory against it.

The idea the design is built around:

**An exchange is a pure function folded over a stream of events.**

```python
state_T = functools.reduce(step, events, state_0)
```

**Today it is one file:** a price-time-priority limit order book for a single symbol, plus a scripted demo. This README describes the code as it is, then lays out the roadmap.

---

## Current state

| Area | Status |
|---|---|
| Limit order matching, price-time priority | ✅ `src/orderbook/order_book.py` |
| Partial fills, multi-level sweeps, resting remainder | ✅ |
| Cancel by order ID | ✅ (lazy deletion) |
| Best bid / best ask | ✅ |
| Accounts | ⬜ `src/account/account.py` is empty |
| Market / IOC / FOK / post-only, replace | ⬜ |
| Multi-symbol routing | ⬜ |
| Tests, type checking, CI | ⬜ none yet |
| Journal / replay / determinism | ⬜ order IDs are `uuid7` (wall-clock and random), so a replay cannot match the original run |

### Quickstart

Requires [uv](https://docs.astral.sh/uv/) and Python **3.14**. The code uses `uuid.uuid7` and the public `heapq.heappush_max` / `heappop_max`, which first appeared in 3.14.

```bash
PYTHONPATH=src uv run main.py
```

`PYTHONPATH=src` is required for now. `pyproject.toml` has no build backend, so `src/` is not installed as a package, and plain `uv run main.py` fails with `ModuleNotFoundError: No module named 'orderbook'`. Fixing this is task 0.1 in the roadmap.

The demo sends 12 scripted orders into an `AAPL` book and prints each order's fills and the top of the book afterwards:

```
# 7 Buy   70 @ 100.15 -> fills: ['60 @ 100.10', '10 @ 100.15'] | bid 100.05 - ask 100.15
# 8 Sell 200 @ 100.00 -> fills: ['50 @ 100.05', '30 @ 100.05', '100 @ 100.00'] | bid none - ask 100.00
#11 Buy  120 @ 100.25 -> fills: ['20 @ 100.00', '30 @ 100.15', '70 @ 100.20'] | bid 99.90 - ask 100.20
```

Lint with `uv run ruff check .`, which passes. `uv run ruff format --check .` currently wants to reformat one file.

### How the book works

```python
book = OrderBook("AAPL")
order_id, trades, remaining = book.add_order(Side.Buy, 100, 10_000)  # qty, price in cents
book.cancel_order(order_id)
book.best_bid(), book.best_ask()   # int cents, or None
```

- **Prices are integer cents.** Inputs are type-checked strictly. `bool` is rejected because `type(x) is not int`, and zero or negative values raise `ValueError`.
- **Each side is a binary heap** of `(price, seq, order_id)` tuples. Asks use a min-heap on `(price, seq)`. Bids use a max-heap on `(price, -seq)`, so the higher price wins and, within a price, the earlier order wins.
- **`orders: dict[UUID, Order]` holds every live order.** Cancelling removes the order from the dict only. `best_bid()` and `best_ask()` discard stale heap tops on read (lazy deletion).
- **Matching** loops while the incoming order crosses. Each fill trades at the *resting* order's price, decrements both quantities, and removes resting orders that reach zero. Any remainder rests on the book.
- `add_order` returns `AddResult(order_id, trades, remaining)`. `Trade` and `AddResult` define `__iter__` so they can be tuple-unpacked.

### Known issues found in review

These are real defects and smells in the current code. Each one is a lesson, and the roadmap fixes all of them.

1. **Unbounded heap growth.** Lazy deletion never compacts. Adding and cancelling 100,000 orders below the best bid leaves **1 live order and 100,001 heap entries**. Real order flow is mostly cancels, so memory grows without limit.
2. **Non-deterministic identity.** `uuid7` mixes wall-clock time with randomness, so the same input produces different IDs on every run. This is incompatible with the "fold over events" thesis.
3. **Queries with side effects.** `best_bid()` and `best_ask()` mutate the heaps. The matching loop depends on `_crosses()` having pruned the heap top before it reads `_bids[0]`. Correctness rests on call order instead of an invariant.
4. **`cancel_order` is used for two purposes**: user cancels, and internal removal of filled orders. When cancel later emits a `Cancelled` report or updates an account, filled orders will be wrongly reported as cancelled.
5. **No depth view.** There is no aggregated quantity per price level, so L2 data would mean scanning a heap.
6. **Trades are missing information**: no aggressor side, sequence number, symbol, or trader. `Order` has no owner, so accounts and self-trade prevention cannot be built on it yet.
7. **Dead or accidental API.** `Order.price` (a `Decimal`) is unused. Using `__iter__` to tuple-unpack dataclasses is a workaround for not designing the return type.
8. **Packaging.** The package name is `order-book`, the description is a placeholder, there is no build system, `src/orderbook` has no `__init__.py`, and there are no type hints on public methods.

---

## Roadmap

The aim is not to reach a working exchange quickly. The aim is to become an engineer who can **design one, defend every decision in it, prove it correct, make it fast, and say what it teaches about markets.** A phase is finished only when its **gate** passes. Each gate is a measurable, adversarial condition that cannot be met by being nearly done.

### Rules of practice

These apply to every phase. They develop taste and judgement more than any single feature does.

- **Decide in writing first.** Every significant choice gets an ADR in `docs/adr/NNN-title.md` covering the context, at least two real alternatives, the decision, its consequences, and **what evidence would reverse it**. Plan for at least 15 ADRs by the end.
- **Predict before you measure.** Before every benchmark or experiment, write the number you expect in `docs/predictions.md`. Afterwards, record the actual number and explain the gap. Calibration is the skill being trained.
- **Delete before you add.** Each phase ends with a pass that removes code. Track the net line count and justify every abstraction that survives.
- **Review yourself as a hostile stranger.** Before closing a phase, write `docs/reviews/phase-N.md` listing the three weakest parts of your own design and the case against each.
- **Timebox and post-mortem.** Estimate every phase in hours. When it closes, write a five-line post-mortem: estimate vs. actual, what you would do differently, and which rule you broke.
- **No new dependency without an ADR.** Use the standard library first, and know what each dependency costs.

---

### Phase 0: Make the existing code honest (≈1 week)

**Goal:** A real package, a test harness, and fixes for every known issue above, before any new feature.

- [ ] 0.1 Package as `src/tlonx/` with a build backend so `uv run main.py` works without `PYTHONPATH`. Move the book into `src/tlonx/core/book.py` (see [Project layout](#project-layout)). Rename the project to `tlonx` and write a real description. Add a `[project.scripts]` entry point, `tlonx = "tlonx.cli:main"`, that runs the demo, so `uv run tlonx` replaces `main.py`. Later phases add `tlonx-exp` and `tlonx-gateway` the same way.
- [ ] 0.2 `mypy --strict`, `ruff check`, `ruff format --check`, `lint-imports`, and `pytest` in GitHub Actions. The build fails on any warning.
- [ ] 0.2a **ADR 001: core/shell layout.** Compare a flat package with the core/shell split, record the decision, and say what would reverse it, for example `core/` needing I/O. Encode the dependency rules as `import-linter` contracts, and prove they work by adding an `import time` to `core/` on a branch and watching CI fail.
- [ ] 0.3 **Turn the demo into a golden test** so the twelve scripted orders and their fills are asserted, not printed.
- [ ] 0.4 Write a **naive reference book**: a sorted list scanned in full on every operation, about 60 lines, obviously correct, and slow. It is the oracle for everything that follows.
- [ ] 0.5 Fix issues 1–8. Replace UUIDs with a sequencer-assigned `OrderId = NewType("OrderId", int)`. Separate `_remove_filled` from `cancel`. Make queries pure.
- [ ] 0.6 Choose the book's data structure **from measurements**. Implement at least two of: heap with periodic compaction, `SortedDict` of price → `deque`, and a dense array indexed by tick offset with an intrusive doubly linked list per level. Benchmark them on add-heavy, cancel-heavy (95% cancels), and sweep-heavy workloads, then record the choice in an ADR.

**Gate:** 100,000 random operation sequences, generated with Hypothesis, produce **identical fills and identical L2 depth** in the real book and the reference book. Memory stays bounded under 10 million add/cancel cycles: plot RSS and show it is flat.

---

### Phase 1: The engine as a pure function (≈2 weeks)

**Goal:** `step(state, event) -> (state, reports)` with no hidden inputs.

- [ ] Domain types: `Price`, `Qty`, `OrderId`, `TraderId`, `Symbol` (`NewType`), and `Side`, `OrderType`, `TimeInForce` (`Enum`)
- [ ] Events: `NewOrder | Cancel | Replace` as `@dataclass(frozen=True, slots=True)`, dispatched with `match` and checked for exhaustiveness with `assert_never`
- [ ] Reports: `Accepted | Rejected(reason) | Fill | Cancelled | Replaced`, with a total ordering by sequence number
- [ ] Order types: limit, market, IOC, FOK (all-or-nothing **without** mutating the book on failure), and post-only (reject or slide, chosen in an ADR)
- [ ] Replace semantics: reducing quantity keeps queue priority; increasing quantity or changing price loses it
- [ ] Multi-symbol `Exchange` with per-symbol tick size and lot size, where an invalid tick is a `Rejected` report and not an exception
- [ ] **Decide and defend** whether exceptions or result values signal rejections, and where that boundary sits

**Gate:**
1. A **differential fuzzer** runs one hour with zero divergence from the reference model on all order types.
2. **Mutation testing** with `mutmut` kills at least 90% of mutants in `book.py` and `engine.py`, which shows the tests detect broken logic and are not just achieving coverage.
3. **Throughput in pure Python** reaches at least **300k events/s** on a mixed workload, with **p99 latency below 15 µs** per event measured with `pyperf`. Write your prediction down first.

---

### Phase 2: Money, risk, and the journal (≈2 weeks)

**Goal:** Trades move money, bad orders never touch the book, and the market survives `kill -9`.

- [ ] `Account`: cash, positions, reserved buying power, realized and unrealized P&L. All money is integer: decide the smallest unit and justify it in an ADR.
- [ ] Pre-trade checks as pure `Protocol` functions: buying power, maximum order size, price collars, and position limits. Their order of evaluation is itself a design decision; write it up.
- [ ] Self-trade prevention with at least two policies (cancel-newest, cancel-oldest, decrement-both) behind one interface
- [ ] Maker-taker fees from `tlonx.toml`, including **negative** (rebate) fees, with conservation still holding
- [ ] **Write-ahead journal**: fixed-width binary records written with `struct`, each with a CRC32. Document the `fsync` policy and its measured cost. Detect and truncate a torn final record on recovery.
- [ ] `replay(journal) -> Exchange` as a fold. **Snapshots** every N events, so recovery means loading the latest snapshot and replaying from there.
- [ ] Market data derived only from reports: L1, L2, L3, and the trade tape. **Market data is never read from engine internals.**

**Gate:**
1. **Crash test:** a harness sends `SIGKILL` to the process at random points 1,000 times. Every recovery produces a state whose hash equals the hash of the journal prefix that was replayed. No lost acknowledged orders and no duplicates.
2. **Conservation:** across 10⁶ random events, total cash and the total shares of each symbol, summed over all accounts plus the fee account, never change.
3. Journal overhead below 20% of throughput with `fsync` batching. Explain the durability you are giving up.

---

### Phase 3: Specification and proof (≈2 weeks)

**Goal:** State precisely what "correct" means and prove the parts that can be proved.

- [ ] **`SPEC.md`**: formal definitions of order, book, match, and the following invariants:
  1. No crossed book after any event
  2. Per-order quantity conservation: `filled + resting + cancelled == original`
  3. Cash and share conservation, including fees
  4. Price-time priority
  5. No execution worse than the limit price
  6. Determinism: `replay(log) == live_state`
- [ ] Hand-written proofs by induction over event sequences for invariants 1, 2, 4, and 5
- [ ] A Hypothesis **`RuleBasedStateMachine`** across many traders and symbols, checking every invariant after every step
- [ ] **Machine-checked proof:** either (a) a **TLA+** model of the matching loop checked with TLC for small bounds, or (b) a **Lean 4** proof that matching preserves "no crossed book" on an abstract list-based book. The point is to discover where the hand proofs were vague.
- [ ] **Call auction**: cumulative supply and demand, maximize executable volume, then minimize imbalance, then minimize distance to the reference price. **Prove** the clearing price exists and is unique under these tie-break rules, or find a counterexample and fix the rules.
- [ ] Trading-phase state machine: `PRE_OPEN → OPENING_AUCTION → CONTINUOUS → CLOSING_AUCTION → CLOSED`, plus `HALTED`, with the legal transitions specified as a table and tested exhaustively

**Gate:** The formal model finds at least one ambiguity in `SPEC.md`, which you fix in both places. If it finds nothing, assume your model is too weak and strengthen it until it does or until you can argue why it can't.

---

### Phase 4: Real data (≈2 weeks)

**Goal:** Prove the engine on real order flow instead of order flow you invented.

- [ ] Write a streaming parser for **NASDAQ TotalView-ITCH 5.0**. Sample files are public at `emi.nasdaq.com/ITCH`. Parse with `struct` or `memoryview`, without loading the file into memory.
- [ ] Rebuild the full-depth book for at least five symbols across a whole trading day
- [ ] Validate the rebuilt book against ITCH's own trade messages and published closing auction prices
- [ ] Profile with `py-spy` and produce a flame graph. Find the top three hotspots and explain each.
- [ ] **Hot path in a compiled language:** port only the book to Rust (via PyO3) *or* C, behind the same `Protocol`. Run the Phase 0 differential fuzzer against it unchanged.

**Gate:** One full trading day for a liquid symbol is rebuilt with **zero** mismatches against ITCH executions. The compiled book is **≥20× faster** than the Python book on the same ITCH replay, and passes every existing test unchanged. If it is not 20× faster, the ADR has to explain why from measurements.

---

### Phase 5: The simulator and microstructure science (≈3 weeks)

**Goal:** Use TlönX as a laboratory. Make falsifiable claims and register them before running.

- [ ] A **discrete-event kernel**: a `heapq` of timestamped actions, simulated time only, and a seeded `numpy.random.Generator` that is **split per agent** so adding an agent doesn't change other agents' random draws
- [ ] `Agent` protocol with a registry built in `__init_subclass__`
- [ ] Agents: noise traders, informed traders, a **Glosten–Milgrom** market maker (Bayesian quotes), an **Avellaneda–Stoikov** market maker (reservation price `r = s − qγσ²(T−t)`, spread `δ = γσ²(T−t) + (2/γ)ln(1 + γ/k)`), and order arrivals driven by a **Hawkes process** (self-exciting)
- [ ] Metrics: quoted, effective, and realized spread; depth; adverse selection; **Kyle's λ** by regression with confidence intervals; price efficiency `|p_t − V|`
- [ ] **Calibrate** the Hawkes parameters by maximum likelihood on the Phase 4 ITCH data, then check whether the simulated spread and depth distributions match the real ones with a goodness-of-fit test
- [ ] **Pre-registered experiments**, with the hypothesis, metric, sample size, and analysis plan written in `experiments/NNN/PLAN.md` **before** running:
  1. The Glosten–Milgrom spread increases with the fraction of informed traders, and prices converge to `V`
  2. A continuous limit order book vs. **frequent batch auctions** (Budish–Cramton–Shim): spread, market-maker P&L, and price discovery under identical order flow
  3. Your own question, one you don't know the answer to
- [ ] Results reported with confidence intervals across at least 30 seeds, and with null results written up as fully as positive ones

**Gate:** Each experiment is reproduced bit for bit from a clean checkout with one command, `uv run tlonx-exp experiments/002`. At least one result contradicts your written prediction, and the write-up explains why.

---

### Phase 6: The network edge (≈2 weeks)

**Goal:** Real clients, real backpressure, and real failure modes.

- [ ] `asyncio` TCP order gateway with a binary protocol of your own design, documented as a spec that a stranger could implement a client from
- [ ] A **single-threaded sequencer** in front of the deterministic core. Every input is stamped and journaled before it is processed.
- [ ] UDP multicast market data with sequence numbers, plus a TCP gap-fill (retransmit) service
- [ ] Backpressure: slow consumers are disconnected and never allowed to stall the engine. Decide and document the policy.
- [ ] Load generator, with latency measured end to end (client send → acknowledgement) as an HDR histogram
- [ ] A **chaos test**: drop and reorder packets and kill clients mid-message. The book stays correct and market data recovers.

**Gate:** 50 simultaneous clients at sustained load for 10 minutes. The p99.9 acknowledgement latency is published together with the measurement method. Zero sequence gaps remain unrecovered. A replay of the journal reproduces the market data byte for byte.

---

### Definition of done

- [ ] Every gate above has passed, with evidence linked from this README
- [ ] `import-linter` contracts pass: the core is pure and every dependency points inward
- [ ] `SPEC.md` contains the invariants, hand proofs, and one machine-checked result
- [ ] One full ITCH trading day is rebuilt exactly
- [ ] Benchmarks are published for both the Python book and the compiled book, next to your predictions
- [ ] At least three pre-registered experiments are complete, with plots, seeds, and conclusions
- [ ] At least 15 ADRs, a post-mortem for each phase, and `docs/predictions.md` showing whether your estimates got better over time

### Beyond

- Stop, iceberg, and pegged orders; circuit breakers and limit-up/limit-down bands
- Pro-rata matching and IEX-style speed bumps as further market-design experiments
- A FIX 4.4 subset gateway, and a byte-for-byte compatibility test against a reference engine
- Formally verify the compiled book (e.g. Kani for Rust)
- Write it up: one long technical essay on what building TlönX taught you that reading never did

---

## Project layout

**Current**

```
main.py                       # scripted 12-order demo (run with PYTHONPATH=src)
src/orderbook/order_book.py   # OrderBook, Order, Trade, AddResult, Side
src/account/account.py        # empty
pyproject.toml                # project "order-book", ruff config, Python ≥3.14
uv.lock                       # pinned dependency versions (committed)
.python-version               # 3.14, read by uv
```

**Target**

The layout follows the project's thesis: a **pure, deterministic core** surrounded by a **shell** that does all the I/O. Dependencies point inward only.

```
src/tlonx/
├── core/             # pure: no I/O, no clock, no randomness; imports nothing outside core/
│   ├── types.py      # NewTypes, enums, events, reports
│   ├── book.py       # OrderBook, price levels
│   ├── reference.py  # naive oracle book for differential testing
│   ├── engine.py     # Exchange, step(), routing
│   ├── account.py    # accounts, positions, P&L
│   ├── risk.py       # pre-trade checks
│   ├── auction.py    # call auction, trading phases
│   └── marketdata.py # L1/L2/L3, trade tape (derived purely from reports)
├── journal/          # WAL, snapshots, replay                  → may import core
├── itch/             # ITCH 5.0 parser and book rebuild        → may import core
├── gateway/          # asyncio order entry, multicast data     → may import core, journal
└── sim/              # kernel, agents, Hawkes, metrics         → may import core
native/               # Rust or C hot path, behind the same Protocol as core/book.py
tests/
docs/adr/  docs/reviews/  docs/predictions.md
experiments/
.github/workflows/ci.yml   # ruff, mypy --strict, lint-imports, pytest
pyproject.toml        # metadata, build backend, tool config (ruff, mypy, import-linter)
uv.lock               # exact resolved versions; committed, never hand-edited
.python-version       # pins 3.14 for uv
SPEC.md  README.md  .gitignore
```

**An application with a library-shaped core.** TlönX is an application: it is the end of the dependency chain, something you run rather than something other projects install. You run it through the commands in `[project.scripts]`, such as `tlonx-exp` and later `tlonx-gateway`. `core/` is still designed like a library: a small, typed public API, minimal dependencies, and no knowledge of its callers. It has several consumers inside this repo: the gateway, the simulator, the ITCH rebuild, the tests, and the native port's differential fuzzer. It is **not** published or split into its own package, because there are no outside consumers to justify versioning and compatibility promises. Split it only when a real second consumer appears, and write an ADR when you do. Because it is an application, `pyproject.toml` may pin dependency versions tightly. A library would declare loose ranges so it stays compatible with its users.

**`uv.lock` is committed**, as uv recommends for every project, library or application. It pins the development, CI, and experiment environment to exactly the same dependency versions, which "reproduced bit for bit" depends on. (People who install a library ignore its lockfile and resolve versions from `pyproject.toml`, so committing it never constrains anyone downstream.) CI runs `uv sync --locked`, so the build fails if the lockfile is stale relative to `pyproject.toml`. Never commit `.venv/`.

Rules, enforced in CI with `import-linter`:

1. `core` imports nothing from `journal`, `itch`, `gateway`, or `sim`.
2. `core` never imports `time`, `datetime`, `random`, `uuid`, `os`, `socket`, `asyncio`, or `threading`. Time and randomness enter only as fields on events.
3. Shell packages don't import each other, except `gateway → journal`.
4. `core/` stays flat. Add a subpackage only when a module outgrows one file or two modules need to be independent, and write an ADR when you do.
