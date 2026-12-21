Four years ago, I created Rings Network. At that time, web3 was not falling, and decentralization and privacy still mattered. I decided to create my ideal network. It is fully decentralized, supports all platforms, and all peers are symmetric.

Usually, when people say "decentralized network", they mean either a distributed relay network (like Tor, Nostr, or Nym) or a server-side-only decentralized network (like eDonkey, BitTorrent, Bitcoin, or Ethereum). But Rings Network is not "semi-decentralized" like that; it is not a relay or server-side only decentralized; it is symmetric, all nodes in the network work the same, and they have the same role, even if it's a normal web browser.

![Fig. 1. Three decentralized topologies: Distributed Relay, Server-Side P2P, and Rings Symmetric Network where browsers and native nodes share the exact same role.](/assets/blog/rings-1-0-is-here/figure-1.png)

To achieve that, we need to make browsers connect directly to each other, make native code also work in web browsers, build a mechanism to store key-value data in our network, and let all nodes, including web browsers, provide services. Those are strict limitations, but they lead directly to our technical selection. So this is why we use WebRTC as our transport layer, because it is the only way to make web browser-based P2P work. And this is also why we use WASM as our runtime layer, because it is the only way to make the same Rust code work in browsers. And above that, we still need a mechanism to make data storage available in the network, which is a DHT (Distributed Hash Table).

There are about four or five major types of DHT algorithms. Some of them are widely applied, like KAD. It is used by Ethereum, eDonkey, IPFS, and a lot of other networks. But I decided to choose Chord as our DHT algorithm. The main reason for this is that Chord is more algebraic than all the others.

From the first line of code of Rings Network, abstract algebra plays a very important role. For example, when we used ECC as our signature algorithm, we coded it as a cyclic group over a finite field (we later upgraded this to hybrid post-quantum cryptography in 1.0). The same reason also applies to Chord: Chord is a 160-bit Abelian group, and if we add a multiplication operation, it becomes a ring. That means we can play more cryptographic tricks on it, such as secret-sharing algorithms.

And on the other hand, because Chord is not like Kademlia, which is widely used in the real world, in the last four years we also had to face and solve a lot of challenges. One of them is data consistency, and we use a semilattice-based CRDT to solve it. And another challenge is overlapping sub-rings. For that, we adopted the Zave stabilization model. I will not write too many details in this article, but now it works great, and we even did formal verification to make sure it is implemented correctly.

Our formal verification is based on Stateright, which is an embedded finite-state model checker written in Rust. It is similar to the TLC checker of TLA+, but lives inside the host language. This avoids having to write a protocol in a separate specification language, and guarantees the verification part and implementation part have the same logic. So actually, with formal verification, we verified 9,496,521 reachable states of Rings Network.

![Fig. 2. The 160-bit algebraic Chord ring with finger-table routing, semilattice CRDT convergence, and formally verified Zave stabilization.](/assets/blog/rings-1-0-is-here/figure-2.png)

Thus, composing all of the above, we have a transport layer (WebRTC), a runtime layer (WASM), and a network and data layer (Chord DHT). This is how a basic Rings Network works, but it is not enough. We still need a privacy layer.

When people hear about WebRTC, their first thought is real IP leaking, and this is a big thing. So after some research, we decided to build a hidden relay based on the Chord DHT. It is based on onion routing and Sphinx, similar to Tor, but the key difference is that it does not rely on centralized directory servers, and uses our DHT for decentralized discovery. It is an independent privacy layer.

![Fig. 3. Independent privacy layer using Sphinx onion routing with decentralized hop discovery over the Chord DHT and no central directory server.](/assets/blog/rings-1-0-is-here/figure-3.png)

And there is another critical issue about WebRTC: sometimes two nodes just can't connect directly, such as peers behind symmetric NATs or strict firewalls. Normally this requires centralized TURN servers. Centralized, but does TURN always mean centralized?

The nature of TURN is a relay server, so we built a decentralized TURN relay based on the DHT and onion network. It works like the Tor project: you connect to an entrance, go through a few hidden hops, and no one knows where the packet comes out or where it goes. So in the worst network situation, if a node cannot connect to any node directly, it can use the TURN service, and it is still as good as what the Tor network guarantees.

![Fig. 4. Decentralized TURN over hidden onion hops for peers behind symmetric NATs or strict firewalls.](/assets/blog/rings-1-0-is-here/figure-4.png)

There is one more thing we added for 1.0: post-quantum cryptography. Standard WebRTC uses DTLS, which still relies on classical key exchange in browsers today. That leaves traffic open to "harvest now, decrypt later" attacks, where someone records encrypted packets now and waits for quantum computers to break ECC later.

So in Rings 1.0, we upgraded the cryptographic stack to hybrid post-quantum algorithms, pairing `secp256k1` with NIST's `ML-KEM-768` for key exchange and `ML-DSA-44` for session signatures. Since browsers do not give us post-quantum WebRTC links yet, we run an inner 1-RTT hybrid KEM handshake on top of WebRTC, and use the same hybrid KEM for E2E streams, sealed mail, Sphinx onion hops, and TURN tickets. For root identities, you can still use existing wallets like Ethereum or Solana, or choose native post-quantum accounts based on `ML-DSA-44` or `SLH-DSA`. All of it runs in WASM and still fits inside the browser's 16 KB WebRTC message limit.

So, in summary, Rings Network is the first symmetric decentralized network, which even supports browsers connecting to each other (WASM and WebRTC). It has a data availability layer (DHT), a privacy layer (Onion Router), decentralized TURN, and hybrid post-quantum cryptography across the stack.

![Fig. 5. Rings 1.0 symmetric architecture stack shared identically by Web Browser (WASM) and Native (Rust) peers.](/assets/blog/rings-1-0-is-here/figure-5.png)

Here is Rings 1.0.
