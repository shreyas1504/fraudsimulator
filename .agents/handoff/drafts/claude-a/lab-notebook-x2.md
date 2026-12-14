# Lab notebook: X2 layered firewall (claude-a), 2026-12-14

- Froze the intent-verifier fixtures (planted mismatches seed 42, benign carts seed 43) and
  committed them with the failing tests before any verifier code existed, as pre-registered.
- **The pre-registered false-mismatch target was missed**, and is recorded rather than fixed.
  On the frozen benign set the verifier flags far more than the 0.01 bound allows (value and
  Wilson CI in results/agentguard/x2_latency.json). Diagnosis after the fact: roughly half are
  artifacts of my own fixture generator (it applies "plural" after the pack-size suffix,
  producing names like "Bookshelf (1 pack)s"); the rest are genuine verifier gaps (filler words
  checked before stemming, so "Hydration packs" loses a word; plurals of short tokens like "HDs";
  a detached "s"). Both are lessons: test-data generators need their own tests, and a
  normaliser should stem before filtering. Retuning against the frozen fixture would have made
  the number meaningless, so the fix needs a new pre-registered fixture (REQ-3).
- **Bug found by a sanity check, not by a test**: the latency stream approved suspiciously
  few payments. Benign agents were tripping the velocity rule because sessions arrive whole, so a
  multi-payment session's later payments are checked before the next session's earlier ones,
  and `count_since(now - window)` counted those *future* events. Fixed with a closed window
  (`count_between`) and a regression test. The first full run (at the commit before the fix) was
  superseded; the pre-registered exactness metrics were identical in both runs.
- **Four of my own tests were vacuous at first**: they built a firewall with one simulator's
  keys and fed it another simulator's stream, so everything declined on unknown keys and the
  assertions passed. Caught when a stronger assertion (all three actions occur) failed. Tests
  now use the stream's own key registry and assert non-vacuity.
- **Encoding malleability**: base64url's last character carries padding bits, so two strings
  decode to one signature. `verify_mandate` now accepts only the canonical encoding; the
  pre-registered "mutate the signature" case would otherwise have passed occasionally.
- **Default friction is high under cold start**: with the stated L4 priors, many benign
  payments from users with little history are stepped up. That is X3's calibration job (fit L4
  on the development split, set `min_step_up_probability` on the calibration split), not
  something to tune here.
- Latency is far inside budget; L1 signature verification is most of it (compare the
  signature-only baseline in the results file).
