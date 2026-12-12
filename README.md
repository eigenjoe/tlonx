# 🗺️ Roadmap

> *"The metaphysicians of Tlön do not seek for the truth or even for verisimilitude, but rather for the astounding."* — J. L. Borges, *Tlön, Uqbar, Orbis Tertius*

TlönX is built in four weeks around one idea:

**An exchange is a pure function folded over a stream of events.**

```python
state_T = functools.reduce(step, events, state_0)
```

Every order, cancel, and trade is an event. The matching engine is a transition function `step(state, event) -> (state', reports)`. Replaying the log reproduces the market exactly. Correctness is stated as theorems in [`SPEC.md`](SPEC.md) and checked by property-based tests. On top of this core sits an agent-based simulator. It is used to test classical microstructure models (Glosten–Milgrom, Kyle, Avellaneda–Stoikov) and to compare market designs.

---

## Design principles

| Principle | What it means in code |
|---|---|
| **Integers, never floats** | Prices are integer ticks. `Price = NewType("Price", int)`. Floats appear only at the edges, for display. |
| **Events are an algebraic data type** | `Event = NewOrder \| Cancel \| Replace`: frozen dataclasses dispatched with `match`. |
| **Deterministic core** | Single-threaded, no wall-clock time, no global randomness. Same log in, same market out. |
| **Invariants are theorems** | Each invariant in `SPEC.md` has a matching Hypothesis property. |
| **Reproducible experiments** | Every simulation takes a seed (`numpy.random.Generator`) and writes its config next to its results. |
| **Strict typing** | `mypy --strict`, `ruff`, and CI on every push. |

---

## Week 1: Types and the matching engine

**Goal:** A correct limit order book for many tickers, with price-time priority.

- [ ] Restructure into a single package: `src/tlonx/` with `types`, `book`, `engine`, `account`
- [ ] Domain types: `Price`, `Qty`, `OrderId`, `TraderId` (`NewType`); `Side`, `OrderType`, `TimeInForce` (`Enum`)
- [ ] Events as `@dataclass(frozen=True, slots=True)`: `NewOrder`, `Cancel`, `Replace`
- [ ] Reports as frozen dataclasses: `Accepted`, `Rejected`, `Fill`, `Cancelled`
- [ ] `OrderBook`: `SortedDict[Price, PriceLevel]` per side, `deque` FIFO queue per level, `dict` index from order ID to order for O(1) cancels
- [ ] Order types: limit, market, IOC, FOK, post-only
- [ ] Partial fills, cancel, cancel/replace (replacing with a larger size or a new price loses time priority)
- [ ] `Exchange`: one book per ticker, with routing by symbol
- [ ] Unit tests with `pytest` for every order type and edge case

**Math:** The book as a pair of ordered sets; matching as a greedy algorithm; complexity analysis of insert, cancel, and match.
**Python:** `NewType`, `Enum`, `slots`, structural pattern matching, `sortedcontainers`.
**Deliverable:** `exchange.submit(NewOrder(...))` returns the right fills in every case.

---

## Week 2: Accounts, risk, and deterministic replay

**Goal:** Trades move money, bad orders are rejected, and the whole market can be rebuilt from its log.

- [ ] `Account`: cash, positions, reserved buying power, realized P&L
- [ ] Pre-trade risk checks, each a pure function `check(order, account) -> Rejected | None`: buying power, maximum order size, price collars (fat-finger limits), position limits
- [ ] Self-trade prevention (cancel-newest policy)
- [ ] Maker-taker fees with a configurable schedule, loaded from `tlonx.toml` via `tomllib`
- [ ] Append-only **journal**: every input event serialized as fixed-width binary records with `struct`
- [ ] `replay(journal) -> Exchange` implemented as a fold, plus a check that `replay(log) == live_state`
- [ ] Market data: L1 (best bid/offer), L2 (depth by price), L3 (every order), and a trade tape, all derived from engine reports

**Math:** Conservation laws, and the exchange as a deterministic state machine. Replay works because `step` is a function.
**Python:** `Protocol` for risk checks, `functools.reduce`, `struct`, context managers for the journal, generators for event streams.
**Deliverable:** A recorded session replays to an identical state, byte for byte.

---

## Week 3: Specification, proofs, and auctions

**Goal:** State what "correct" means, prove what can be proved, and test the rest.

- [ ] Write **`SPEC.md`**: formal definitions of book, order, and match, plus the invariants as theorems:
  1. **No crossed book:** after every event, `best_bid < best_ask`
  2. **Quantity conservation:** `filled + resting + cancelled == original` for every order
  3. **Cash and share conservation:** totals across all accounts, including the fee account, never change
  4. **Price-time priority:** fills happen at the best price first, then in FIFO order within a price level
  5. **No price worsening:** a limit order never executes worse than its limit
  6. **Determinism:** `replay(log) == live_state`
- [ ] Hand-written proofs for 1, 2, 4, and 5 (short, in `SPEC.md`)
- [ ] **Hypothesis `RuleBasedStateMachine`**: random interleavings of submits, cancels, and replaces across many traders, with every invariant checked after every step
- [ ] **Call auction** (opening and closing): build cumulative supply and demand curves, choose the price that **maximizes executable volume**, then break ties by minimum imbalance, then by closeness to a reference price
- [ ] Prove the clearing price exists and is unique under the tie-break rules
- [ ] Trading-phase state machine: `PRE_OPEN → AUCTION → CONTINUOUS → CLOSING_AUCTION → CLOSED`, plus `HALTED`
- [ ] Benchmarks with `pyperf`; profiling with `cProfile` and `py-spy`; throughput and p50/p99 latency reported in the README

**Math:** Proof by induction over event sequences, monotone step functions, existence and uniqueness of the clearing price.
**Python:** Stateful property-based testing, `Enum`-driven state machines, profiling.
**Deliverable:** `SPEC.md` with proofs, a property-test suite that runs thousands of random markets, and published benchmarks.

---

## Week 4: The simulator and microstructure experiments

**Goal:** Use TlönX as a laboratory for theories of market microstructure.

- [ ] **Discrete-event simulator**: a priority queue (`heapq`) of timestamped agent actions; Poisson order arrivals; seeded `numpy` random generator
- [ ] `Agent` protocol plus an automatic registry built with `__init_subclass__`, so new strategies plug in by subclassing
- [ ] Agents:
  - [ ] **Noise traders:** random arrivals, sizes, and sides
  - [ ] **Informed traders:** know the true value `V` and trade when price deviates from it
  - [ ] **Glosten–Milgrom market maker:** Bayesian quotes, bid = `E[V | sell]` and ask = `E[V | buy]`
  - [ ] **Avellaneda–Stoikov market maker:** reservation price `r = s − qγσ²(T−t)` and spread `δ = γσ²(T−t) + (2/γ)·ln(1 + γ/k)`
- [ ] **Metrics** (exported to `pandas`, plotted with `matplotlib`): quoted and effective spread, depth, realized spread, adverse selection, **Kyle's λ** estimated by regressing price changes on signed order flow, and price efficiency `|p_t − V|`
- [ ] **Validation:** confirm the Glosten–Milgrom spread widens as the share of informed traders grows, and that prices converge to `V`
- [ ] **Experiment:** continuous limit order book vs. frequent batch auctions. Compare spread, market-maker P&L, and price discovery under the same order flow
- [ ] Write-up: `experiments/README.md` with plots, parameters, seeds, and conclusions

**Math:** Bayesian updating, Poisson processes, the stochastic control behind Avellaneda–Stoikov, linear regression, experimental design.
**Python:** `heapq`, `Protocol`, `__init_subclass__` plugin registries, `numpy`, `pandas`, `matplotlib`.
**Deliverable:** A reproducible experiment showing how market design changes market quality.

---

## Definition of done (end of week 4)

- [ ] `uv run pytest` passes, including the property-based suite
- [ ] `mypy --strict` and `ruff` are clean, enforced in CI
- [ ] `SPEC.md` states every invariant, with proofs where possible
- [ ] Any session can be replayed deterministically from its journal
- [ ] Benchmark numbers are published in the README
- [ ] At least one complete market-design experiment with plots and a write-up

---

## Beyond week 4

- `asyncio` TCP gateway with a binary protocol (or a FIX subset) and multi-client market data
- Stop orders, iceberg orders, pegged orders
- Circuit breakers and limit-up/limit-down bands
- Hawkes processes for self-exciting order arrivals
- IEX-style speed bump and pro-rata matching experiments
- Compiling the hot path with `mypyc`

---

## Project layout (target)

```
src/tlonx/
├── types.py        # NewTypes, enums, events, reports
├── book.py         # OrderBook, PriceLevel
├── engine.py       # Exchange, step(), routing
├── account.py      # Accounts, positions, P&L
├── risk.py         # Pre-trade checks
├── journal.py      # Binary event log, replay
├── marketdata.py   # L1/L2/L3, trade tape
├── auction.py      # Call auction, trading phases
└── sim/
    ├── kernel.py   # Discrete-event loop
    ├── agents.py   # Noise, informed, GM, AS
    └── metrics.py  # Spreads, Kyle's λ, adverse selection
tests/
SPEC.md
experiments/
```