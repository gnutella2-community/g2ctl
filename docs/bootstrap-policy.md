# Which hub next

**Status.** Decided, and in part implemented (M10d, M10e, M10f). g2ctl is alpha research software, and these are rules of its laboratory client, not of Gnutella2. The comparison with other clients comes from reading, and none of them was run.

A leaf has the answer of a web cache and a list of hubs that it may contact. This page compares what the sources say about the next hub with what the client in [`second-hub/`](../second-hub/client.blood) does, and gives the reasons for three decisions:

| Decision | State |
|---|---|
| **1. Limits:** three permits in the type of the client. A limit in the selector only when it gets a second caller, and then refuse a longer list as a whole | As it was. There is no second caller, so the selector has no limit |
| **2. Going on:** after a `503`, a node that does not say that it is a hub, or a node that does not agree on Gnutella2, try the next hub that is *already* permitted and named by the cache. Do not take hubs from a refusal | Implemented, for this client only |
| **3. Next experiment:** a real `503` from the first hub | Done: the [twenty-second experiment](research.md#twenty-second-experiment) |

What is not decided is [at the end](#open-questions).

## Sources

The reference is [gnutella2-spec](https://github.com/gnutella2-community/gnutella2-spec/tree/5be0084c79f6afa17bf401021ccd65fe8b0c7f67) at commit `5be0084c`. Three of its pages matter: [GWebCache](https://github.com/gnutella2-community/gnutella2-spec/blob/5be0084c79f6afa17bf401021ccd65fe8b0c7f67/specifications/gwebcache.md), [connections](https://github.com/gnutella2-community/gnutella2-spec/blob/5be0084c79f6afa17bf401021ccd65fe8b0c7f67/specifications/connections.md) and [TCP connection](https://github.com/gnutella2-community/gnutella2-spec/blob/5be0084c79f6afa17bf401021ccd65fe8b0c7f67/specifications/tcp-connection.md). Four clients were read and none was run:

| Client | Commit | Read in |
|---|---|---|
| GnucDNA | `75633f57984e8dd43740a1e3f0438f084db383b7` | `GnuCache.cpp`, `CGnuCache::Timer`, `CGnuCache::AddKnown`; `G2Control.cpp`, `CG2Control::ManageNodes`, `CG2Control::TryConnect`, `CG2Control::ConnectFromCache`, `CG2Control::Timer`, `CG2Control::HourlyTimer`; `G2Node.cpp`, `CG2Node::ParseOutboundHandshake`, `CG2Node::ParseTryHeader` |
| Sharelin | `7449688bc055cf05acc747563d6a0f5448d8b166` | `src/g2net/connectorsmanager.cpp`, `ConnectorsManager::connect`, `ConnectorsManager::tick`; `src/g2net/connector_impl.cpp`, `ConnectorImpl::handleReply`; `src/g2net/hubcache.cpp`, `HubCache::touch`, `HubCache::random` |
| Quazaa | `850a70bdb58a7c1bab5182249cc77bb3739f5815` | `Quazaa/NetworkCore/g2node.cpp`, `CG2Node::parseIncomingHandshake`, `CG2Node::parseOutgoingHandshake` |
| Shareaza | `99e7964a6a800ae0c5df6372a7e4d62fc85dd1e7` | `shareaza/NeighboursWithConnect.cpp`, `CNeighboursWithConnect::Maintain`; `shareaza/HostCache.h`, the order of `CHostCacheIndex`. Read for the order and the number of attempts |

GnucDNA and Sharelin have a leaf that goes the whole way from the answer of a cache to a session, and the code for it is their own. In Sharelin, two files for query hash tables say that part of them comes from Shareaza, and they are not on this way. Whether Quazaa is independent of Shareaza was not examined, so it counts as no separate confirmation.

**All of them are long-running clients.** They keep a list of hubs and want two or three connections. g2ctl asks a cache once, wants one session, and forgets everything. So a habit of theirs is a hint and not a rule for it.

## What the sources say

"Advice" is a step that a page of the reference recommends, and "example" is its worked example. Neither is a requirement of the protocol.

| Question | Reference | Clients | g2ctl |
|---|---|---|---|
| Order | No rule for the answer of a cache. The example takes its order. The node's *own* list is sorted by the time when a hub was last seen. An age is the time since the address was submitted | GnucDNA shuffles the answer. Sharelin picks at random. Shareaza takes the hub that was seen last | The lowest age |
| Same age | No rule | Not compared | The first one in the answer |
| Repeated address | No rule | Sharelin keeps one entry for an IP address, whatever the port. GnucDNA does not try an IP address again until it clears its list of those tried: when it asks a cache again, every hour, or when the list is long | One entry for an address *and port*, its first place and its lowest age |
| Missing age | The layout has one | GnucDNA does not use the age | The whole answer is refused |
| Refused TCP connection, or none in time | Advice: give up after a time limit, and try the next hub | GnucDNA, Sharelin and Shareaza go on | Goes on |
| Error on this side | Not stated | Not compared | Stops |
| Attempts in all | No limit. About 20 from the node's *own* list before it asks a cache (H10) | No limit found for one search. GnucDNA, Sharelin and Shareaza make several attempts at a time | Three, one at a time |
| The node is no hub, or does not agree on Gnutella2 | Example: try the next candidate | GnucDNA refuses a leaf, and goes on | Goes on, since M10d |
| `503` without other hubs | Example: try the next candidate | GnucDNA and Sharelin go on | Goes on, since M10d |
| `503` with other hubs | Advice: read them. Example: try them after the candidates | GnucDNA and Sharelin add them to their own list, and Quazaa does when the two agree on Gnutella2. GnucDNA puts them before the others | Goes on, since M10d, and does not read them |
| Another code, or a first line that cannot be read | Example: try the next candidate | GnucDNA and Sharelin go on | Stops |
| Handshake that is not complete in time | Advice: the same time limit, and the next hub | GnucDNA and Sharelin give up and go on | Stops, as a protocol error |
| When the search is over | Advice: when there are enough connections, two in the wiki | GnucDNA and Sharelin count a hub at the end of the handshake, and keep no more than their number | At the first active session |
| The hub leaves before the first `/PI` | Not stated | GnucDNA and Sharelin search again when a connection is missing | The search stays over |

**There is an order between sources.** The developers' guide says that a client may ask a cache only if it has no other way: its own list and the `X-Try` headers come first, and there is at most one request an hour ([H7, H10](https://github.com/gnutella2-community/gnutella2-spec/blob/5be0084c79f6afa17bf401021ccd65fe8b0c7f67/specifications/gwebcache.md#what-the-documents-say)). This client has no list, and asks once before any handshake, so it keeps to that. Two things follow:

- A later client that asks a cache *again* must first use the hubs that refusals named. Decision 2 holds only as long as there is one request.
- The client remembers nothing, so nothing keeps a person from starting it twice within the hour. With a test cache that does no harm.

**The example applies to this client, and does not bind it.** It is about a leaf that knows no hub and asks a cache, which is this case. But it is a synthetic example. No statement with an identifier on those pages requires a leaf to go on after a refusal, orders the candidates of one answer, or limits the attempts. So stopping after a refusal, as this client did before M10d, was a difference and not a violation.

## Two lists

| | Candidates | Permits |
|---|---|---|
| Who makes it | The web cache | The person who starts the client |
| What it says | Somebody submitted this address, so long ago | This address and port may be contacted |
| How long it holds | For one answer and one plan | For one run of the client |
| What a hub can add to it | Nothing | **Nothing, ever** |

A hub is tried only if it is in both. So there are two different things to do with a hub that a refusal names:

- **It is already a candidate with a permit.** Trying it later is nothing new. Its place and its age stay, whether the refusal names it or not.
- **It is not.** Trying it means a new candidate from another source, and it would need a permit all the same.

If names from refusals are ever read, each needs its source beside it, one entry for each address and port, and no place in the order by age: `X-Try-Hubs` says when a hub was last *seen*, and the cache says when it was *submitted*. The two times cannot be compared.

## Decision 1: limits

Three numbers are easy to mix up:

| Number | Where | What it is for |
|---|---|---|
| 64 hosts | [`gwc.blood`](../gwc.blood), for each answer | The memory of the reader |
| 3 permits | `Three` in [`second-hub/attempt.blood`](../second-hub/attempt.blood) | Who may be contacted |
| 3 attempts | [`hub_plan.blood`](../hub_plan.blood), for each plan | The load on others, and the time |

With three permits the limit of three attempts never acts by itself: after the third failure no hub is left, and the plan ends because the list is exhausted.

The selector itself takes a list of permits of any length. Its function is private, and the only way to it from outside takes a `Three`. So no long list can reach it today.

| Option | For | Against |
|---|---|---|
| **Three in the type of the client (chosen)** | A fourth permit does not compile. Nothing to test or to report | Each other caller needs its own type |
| A limit in the selector | Holds for every caller | A new end of a plan that nobody can reach today |
| An index of the permits | The work no longer grows with both lists | More code to check, for a cost that was not seen to matter |

**When a second caller comes,** the selector should take at most 64 permits, as they are given, and refuse a longer list before it compares anything. 64 is the only large size that was measured: [one plan with 64 hosts and 64 permits](research.md#cost-m10a) took about 711,000 steps. That is one old number, and says nothing about the time.

**Refuse, and never cut.** With a list that is cut, the order of the permits decides who may be contacted, while today it changes nothing. And the person would not learn that a hub was left out.

*What could change this:* a caller that reads its permits from a file, or a measurement in which the comparison is a large part of a run.

## Decision 2: going on

| The hub | Before | Now | Why |
|---|---|---|---|
| Answers `503` | Stop | **Next** | The code does not say whether the cause is the hub or this leaf. Going on costs at most two more connections, to hubs that are permitted |
| Accepts, and does not say that it is a hub | Stop | **Next** | The example goes on when the node is no hub. An answer without the role counts as the same: this leaf cannot use it, and that is about one node. A node that *says* it is no hub gets a [refusal](research.md#twenty-third-experiment) first |
| Accepts, and does not agree on Gnutella2 | Stop | **Next** | The example goes on, and the answer is about one node |
| Refuses with another code | Stop | Stop | Quazaa has `403` for a client that it does not want. Each other hub could say the same |
| Sends a malformed answer, contradicts itself, compresses without an offer, ends early or is not ready in time | Stop | Stop | One of the two sides may be wrong, or the experiment. That should be seen, and not hidden behind the next attempt |

**The `503` has two meanings.** Quazaa answers `503` when it has no room, and also to a first block that it does not take, such as one without a role (`CG2Node::parseIncomingHandshake`, and [R2](https://github.com/gnutella2-community/gnutella2-spec/blob/5be0084c79f6afa17bf401021ccd65fe8b0c7f67/specifications/tcp-connection.md)). In the second case each hub of that kind says it again. So the report must show the code of *each* refusal. A plan in which all three hubs said `503` is a reason to look at the first block of this leaf, and not by itself a sign that the network is full.

**The last two rows still differ from the sources, on purpose.** The advice and the example go on there too. GnucDNA and Sharelin also go on after another code, and when the answer is not ready in time. They want a connection, and this client wants to know why it got none.

The next hub is always one that the cache named and the person permitted. Three attempts stay the limit, for all reasons together, and a stop or an error on this side still ends the plan. The three cases have outcomes of their own in the report, with the code. A `503` counts only as a whole block whose lines can be read and do not contradict each other. The [table of all cases](research.md#what-an-answer-leads-to) has the rest.

**An example.** A, B and C are permitted. A answers `503` and names C and E. E is not permitted.

| Rule | The cache names A, B, C with the ages 10, 20, 30. B takes the leaf | The cache names only A and B. B answers `503` too |
|---|---|---|
| Before | A | A |
| **Now** | A, B | A, B, and the list is exhausted |
| Hubs of a refusal first, with a permit | A, C, and B only if C fails | A, C, and B only if C fails |
| The example of the reference, with the same permits | A, B | A, B, C |

Nobody contacts E. In the second case this rule leaves out a hub that is permitted and that A named, because the cache did not name it. That is the price of one source.

This does not say that the rule finds a hub more often. Nobody measured that. It also does not say that a low age is a good sign: the order by age is a choice that makes a run repeatable.

*What could change this:* a statement in the reference on what a leaf must do after a refusal, runs in which a second attempt hides an error of this leaf, or a client that asks a cache more than once.

## Decision 3: the next experiment

This was the choice before the [twenty-second experiment](research.md#twenty-second-experiment), which took the first row.

| Gap | What it would show | Repeatable | Cost |
|---|---|---|---|
| **1. What follows a real `503`** | The only one that decides between two rules: who is contacted after it | Yes: the hub decides | Small: the test hub of the [seventeenth experiment](research.md#seventeenth-experiment) already gives a `503` that names another hub |
| 2. A TCP connection that does not open | That the time of A ends and B gets its own. The scripted tests have it already | Depends on how the kernel treats a full queue of a listener | At least 4 seconds a run |
| 3. A stop between A and B | That the gap before the next connection is as small as thought | No: the moment cannot be hit from outside | Many runs, and no certain result |

**What was run.** The cache names C, A and B, and these three are the permits. A answers the first block with a `503` that names C. The client before the change asked A only. The client now asks A and B, in ten runs of ten, and nobody asks C. With a `503` that has no end it asks A only.

**What differs from the plan.** A was to name also E, a hub without a permit. That case has scripted sockets only, because a client that is wrong there would leave the three permitted hubs. A wrong client that asks a hub without a permit was also tried with scripted sockets only. The one that puts C before B was found with real sockets too.

**The third row was run later,** in the [twenty-fourth experiment](research.md#twenty-fourth-experiment). The table was wrong about it: the moment can be hit, and each time, because the trace can hold the client there. It shows that a stop that is there when the client looks keeps it from connecting to B. It does not show that the time between that look and the next connection is small. That time is there, and a stop in it lets the connection begin.

## Open questions

- **Asking a cache again.** A client that does must first use the hubs that refusals named, or go against H7. So decision 2 has to be looked at again when the client asks more than once.
- **The third block, in two cases.** A node that says it is no hub gets a refusal since the [twenty-third experiment](research.md#who-says-what-and-who-owes-it), as the wiki asks. To one that does not say its role, or does not agree on Gnutella2, this client says nothing and closes. The alternatives for the role are the same 503, or the 403 of gtk-gnutella. Those for the network are the 503 of GnucDNA, or the 406 of gtk-gnutella. No specification of Gnutella2 that was read says which, and for the network the wiki asks only for the end.
- **A connection that does not open in time.** It is simulated only, and proposed as the next experiment.
- **A limit in the selector.** It waits for a second caller.
- **Codes.** Which ones hubs give for which reason was looked at in Quazaa only, and not in a run.
- **Two hubs.** A leaf that wants two needs another rule for the end of the search.
