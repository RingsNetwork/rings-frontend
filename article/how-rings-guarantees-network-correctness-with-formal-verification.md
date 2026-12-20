![How Rings Guarantees Network Correctness with Formal Verification](/assets/blog/how-rings-guarantees-network-correctness-with-formal-verification/cover.png)

Rings Network has been in development for four years. Because of its architecture, it combines multi-step WebRTC handshakes, Chord DHT overlay topology state, and Sphinx/AEZ onion circuit state, so making sure the network works reliably in every situation is really hard. On a live mesh, browser tabs join and leave every few seconds. And in a semi-connected `(ABC)(CDE)` topology where NATs block a direct link between `A` and `E`, `A` and `E` still need to talk reliably through `C`. These interactions are subtle, and for a long time they caused a lot of bugs.

![Fig. 1. Three coupled asynchronous state machines under browser churn and semi-connected WebRTC topologies.](/assets/blog/how-rings-guarantees-network-correctness-with-formal-verification/figure-1.png)

## 1. Avoiding Specification Drift with Embedded Model Checking

Formal verification is the natural way to handle this. But traditional standalone tools like TLA+, Coq, or Lean 4 have a big problem: even if you prove theorems on an abstract spec, hundreds of thousands of lines of Rust code keep changing. Sooner or later you get *specification drift*. The spec you proved and the code you actually run are no longer the same thing, so the proof does not guarantee much about the production binary.

So we needed a verification approach that lives inside the codebase itself, where specification drift cannot happen. That is why we started with Stateright.

Stateright is an embedded finite-state model checker written in Rust (similar to TLA+'s TLC checker, but inside the host language). Instead of rewriting a protocol in another specification language, you implement Stateright's `Model` trait directly on your real Rust state structs. It simulates packet loss, reordering, duplicate delivery, timeouts, and node crashes in memory, and explores reachable state interleavings with breadth-first search. When we change a single line of production code, the model checker runs that exact new line.

## 2. Algebraic Carriers and Monadic Effect Isolation

To make formal verification work, the system itself has to be formally expressible. This work actually started four years ago, when I wrote the first lines of Rings. When we implemented Chord, we modeled its identifier space explicitly as the finite ring `Z/2^160Z`. And when we built end-to-end encryption like ElGamal, we wrote the protocols on top of abstract algebraic traits (abelian groups, finite fields, and module actions), instead of putting curve-specific calls everywhere in the codebase.

In the past six months, we pushed this same idea across the rest of the runtime. Replicated DHT storage was refactored onto CRDT join-semilattices (`EntryCrdt`), local crash recovery onto committed-memory product lattices, and multi-hop onion circuits and remote calls onto typed Kleisli pipelines. We also used functors and writer-monad style transitions to separate pure state functions from side effects. Core reducers take `(State, Event)` and return `(State', Effects)` as plain data, and an outer interpreter handles socket I/O, timers, and disk writes. Because the core is pure, we can test and falsify it directly.

![Fig. 2. Algebraic carriers across layers and functor/writer-monad separation of pure transitions from I/O effects.](/assets/blog/how-rings-guarantees-network-correctness-with-formal-verification/figure-2.png)

## 3. From Stateright to an In-House Wasm Model Checker

With that separation, we modeled our subsystems in Stateright: generational transport flow-control windows (5.91 million states on its own), ICE candidate settling, CorrectChord stabilization, CRDT replica handoffs under crashes, Sphinx/AEZ onion admission accounting, anti-replay filters, and Onion-TURN NAT bridges.

But when we worked on our hardest problem, which is frequent browser disconnect and rejoin churn across connection generations, we hit two limits in Stateright:

1. Stateright depends on a multithreaded native runtime and cannot compile to `wasm32-unknown-unknown`. Because a large part of Rings nodes run in web browsers, this was a problem for us.
2. A ring cannot converge while links keep flapping. What we really need to verify is *conditional liveness*, meaning that once churn stops, the protocol always converges back to the Chord fixpoint under weak fairness (`WF`) and strong fairness (`SF`). To check that properly, we need strongly connected component (SCC / Streett trap) analysis on the reachable state graph.

So besides Stateright, we wrote our own model checker called `CheckedModel`, in about 920 lines of single-threaded, allocation-only Rust ([`crates/core/src/swarm/transport/test_model_check.rs`](https://github.com/RingsNetwork/rings/blob/master/crates/core/src/swarm/transport/test_model_check.rs)). It runs directly on the shipped `TopologyState` and `ConnectionLifecycleRegistry`, tracks visited states with a 128-bit salted SipHash fingerprint, and checks both safety (`Always`) and fair-suffix liveness in one BFS pass. Because it does not need threads, our headless Chrome CI compiles the same checker to WebAssembly and runs the exact same search on `wasm32` and 64-bit native. And since `usize` hashes as 32 bits on Wasm and 64 bits on native, getting the same state count on both targets also rules out fingerprint collisions.

![Fig. 3. Dual model-checking architecture combining embedded Stateright suites with the in-house Wasm-compatible CheckedModel engine.](/assets/blog/how-rings-guarantees-network-correctness-with-formal-verification/figure-3.png)

## 4. Mutant Refutation Across 9.50 Million Reachable States

There is one more problem with model checking: how do we make sure an invariant we wrote is not vacuous? If an assertion has a small bug and always evaluates to `true`, it can pass ten million states while actually checking nothing.

So we added *mutant refutation*. We put 54 single-line fault switches into the models, like allowing replayed onion cells, skipping per-slot sender caps, deleting local replicas before the successor acknowledges them, or letting callbacks from an old connection change the routing table. In CI, the production code must pass all 16 model suites (**9,496,521 reachable states**) with zero violations. Then CI turns on each of the **54 mutants** and requires **54 / 54 to fail** with a minimal counterexample trace (for example, the four rejoin mutants all fail within 10 to 788 states in 9.4 ms total).

![Fig. 4. Quantitative summary of 9.50M verified states and 54 refuted safety mutants across Rings 1.0.](/assets/blog/how-rings-guarantees-network-correctness-with-formal-verification/figure-4.png)

Together with strict-provenance Miri on core pointer invariants and ASan/LSan on `fsync` durability and C FFI bindings, the whole suite finishes in about 100 seconds in CI. Finite-state model checking still has its limits (open-network Sybil resistance and economic incentives belong to epoch-randomized placement and DRanking in Rings 2.0), but for WebRTC handshakes, non-transitive bridges, and browser churn bugs, it works well and we do not have to guess with random `sleep`s in tests anymore.

## Further reading

- [Rings 1.0 Whitepaper](https://rings.rs/papers/rings/): Section 10 formal verification state relations, Table VI metrics, and Rejoin BFS breakdown
- [One Lookup, Many Fingers](https://rings.rs/blog/one-lookup-many-fingers/): range-proved finger convergence for browser meshes
- [Correctness: How We Build Distributed Systems Correct](https://rings.rs/blog/correctness-how-we-build-distributed-system-correct/): algebraic curve laws, CRDT semilattices, and pure state-effect transitions
- [Chord DHT & CRDT Storage](https://rings.rs/docs/advanced-topic/chord.html): overlay stabilization, gap bridging, and storage replication

github: [https://github.com/RingsNetwork/rings](https://github.com/RingsNetwork/rings)
