# Validation status, requirements before deployment, and security limits

## What has been shown

All quantitative results come from synthetic or transcribed inputs. The tests and reference checks
show that the code does what the documented rules say (verification). They do not show that the
rules lead to better decisions in a real incident (validation). The bench prototype used
uncalibrated sensors; its readings are not used as inputs.

## What is required before operational use

1. **Sensor and timing validation.** Calibrate the sensors against reference instruments (for
   heart rate, a reference ECG or pulse oximeter), and qualify the clocks that produce
   `measured_at` and `received_at`.
2. **Communication tests.** Measure packet loss, delay and buffer behaviour of the actual radio and
   gateway setup under the expected failure modes (gateway loss, power loss, interference), and set
   the freshness horizon and gate thresholds from those measurements.
3. **Retrospective replay on independently acquired data** with retained primary logs, comparing
   the evidence states and proposals with what was known and decided at the time.
4. **Exercises with coordinators and rescue teams** (table-top, then live drills) to measure
   whether the displays and proposals change decisions, decision time and error rates, compared
   with current practice.
5. **Safety, security and regulatory assessment** for the intended use (functional safety,
   operational-technology security, medical-device regulation if physiological alarms are used).

## Security guarantees and limits

| Mechanism | What it protects against | What it does not protect against |
|---|---|---|
| CRC-16/CCITT on frames | Accidental corruption in transit | Any deliberate modification (no key) |
| Identity key and quarantine | Duplicate delivery; a changed payload under an existing identity (both versions kept) | A forged record with a new identity |
| Unkeyed SHA-256 hash chain of approvals and rejections (`audit.jsonl`) | Accidental or naive edits, insertions, reordering or deletion of *earlier* entries, detected by `verify-audit` | (a) Anyone with write access can recompute the chain after rewriting it; (b) truncation of the most recent entries is not detected; (c) it does not prove who wrote an entry or when |
| Declared approval role | Mistakes: an approval with the wrong role or no reason is refused | Impersonation: the role is a declared value, not an authenticated identity |

Protection against deliberate modification requires at least one of: periodically recording the
current head hash and entry count outside the system (an external anchor, for example in a separate
log or on paper), a keyed chain (HMAC) with the key held outside the writing process, digital
signatures by authenticated users, or write-once storage. None of these is implemented. The
prototype packets are neither encrypted nor authenticated. Deployment in operational-technology
environments requires integrity and availability controls (NIST SP 800-82r3) that the software does
not provide.
