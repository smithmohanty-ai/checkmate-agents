# CheckMate Agents

An agent organization where every output has one owner, one independent checker, and a person who signs.

> Working name. The product name lives in one place, `src/checkmate_agents/brand.py`; see [Renaming](#renaming).

## The problem

Multi-agent systems are good at producing artifacts and bad at standing behind them. A supervisor hands work to specialist agents, the specialists write something plausible, and the result ships because nobody in the loop was accountable for checking it. When a person does review, the review is usually after the fact, and nothing ties their sign-off to the exact version they read.

CheckMate Agents makes three things structural rather than optional:

1. **One owner per output.** Each artifact is written by exactly one owner agent, named in a charter.
2. **One independent checker per owner.** The checker is read-only and runs on a different model family. Deterministic checks run first; model judgment comes second. A failed check sends the work back with reasons, at most twice, then escalates.
3. **A person who signs.** Nothing is released until a person approves, and the approval is bound to the content hashes of the artifacts they saw. Change one byte afterwards and the approval is void.

Every step lands in an append-only, hash-chained ledger.

## Who it is for

- Teams putting agents in front of customer-facing deliverables who need an audit trail, not a chat log.
- Engineers who want a small, readable reference for owner/checker/approver patterns without adopting a framework.

## Status

Phase 1 (in progress): command-line demo on recorded model replies. No API keys needed.

## License

MIT. See [LICENSE](LICENSE).
