# Pilot evaluation on the 8 scan-eligible lab records

Owner values: `owner_values.csv` (SHA-256 a734732091656443…, verified unchanged). Model f = I·E·(3H+2M)/625, τ = 0.4.

## A. Realistic run from the scan-only state (Algorithm 1)

| Service | I | E | H | M | True score | Reference | Midpoint (scan-only) | Upper bound (scan-only) | Certified (scan-only) | Eq. 4 questions | Fixed-order questions | Final certified | Final range |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| control:25 | 2 | 3 | 2 | 2 | 0.096 | low | low | high | unresolved | 2 (I,H) | 2 (I,E) | low | [0.051, 0.256] |
| mailsrv:22 | 4 | 3 | 3 | 3 | 0.288 | low | low | high | unresolved | 3 (I,E,H) | 3 (I,E,H) | low | [0.211, 0.365] |
| mailweb:22 | 4 | 3 | 3 | 3 | 0.288 | low | low | high | unresolved | 3 (I,E,H) | 3 (I,E,H) | low | [0.211, 0.365] |
| rproxy:443 | 4 | 5 | 4 | 2 | 0.512 | high | low | high | unresolved | 3 (I,E,H) | 3 (I,E,H) | high | [0.448, 0.704] |
| sso1:8443 | 5 | 3 | 3 | 2 | 0.312 | low | low | high | unresolved | 4 (I,H,E,M) | 4 (I,E,H,M) | low | [0.312, 0.312] |
| sso2:8443 | 5 | 3 | 3 | 2 | 0.312 | low | low | high | unresolved | 4 (I,H,E,M) | 4 (I,E,H,M) | low | [0.312, 0.312] |
| sso3:8443 | 5 | 3 | 3 | 2 | 0.312 | low | low | high | unresolved | 4 (I,H,E,M) | 4 (I,E,H,M) | low | [0.312, 0.312] |
| sso_haproxy:443 | 5 | 5 | 3 | 2 | 0.520 | high | low | high | unresolved | 3 (I,H,E) | 3 (I,E,H) | high | [0.440, 0.760] |

- Reference: 2 high, 6 low.
- Midpoint (scan-only) wrongly defers 2 of 2 high records; upper bound wrongly escalates 6 of 6 low records.
- Certification: 0 of 8 decided from scan evidence; after acquisition all 8 decided, 0 wrong.
- Questions to certify all 8: Eq. 4 = 26 (mean 3.25), fixed order = 26 (mean 3.25); answering all owner questions would take 32 (4 per record).

## B. Controlled omissions (all 16 masks per record, hidden field → {1..5})

| Hidden fields k | Pairs | Ref. high | Midpoint FNR | Midpoint FPR | Upper FPR | Certified coverage | Certified errors | Mean Eq. 4 queries | Mean fixed queries |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 8 | 2 | 0.0% (0/2) | 0.0% (0/6) | 0.0% (0/6) | 100.0% (8/8) | 0 | 0.00 | 0.00 |
| 1 | 32 | 8 | 50.0% (4/8) | 0.0% (0/24) | 54.2% (13/24) | 40.6% (13/32) | 0 | 0.59 | 0.59 |
| 2 | 48 | 12 | 75.0% (9/12) | 0.0% (0/36) | 88.9% (32/36) | 8.3% (4/48) | 0 | 1.54 | 1.54 |
| 3 | 32 | 8 | 100.0% (8/8) | 0.0% (0/24) | 100.0% (24/24) | 0.0% (0/32) | 0 | 2.38 | 2.38 |
| 4 | 8 | 2 | 100.0% (2/2) | 0.0% (0/6) | 100.0% (6/6) | 0.0% (0/8) | 0 | 3.25 | 3.25 |

## C. Certified ordering (i before j only if ℓ_i > u_j)

- Scan-only: 0 of 28 pairs ordered.
- Full owner evidence: 24 of 28 pairs ordered (ties between identical records stay unordered).

Ranking with full evidence:

- sso_haproxy:443: 0.520 (high)
- rproxy:443: 0.512 (high)
- sso1:8443: 0.312 (low)
- sso2:8443: 0.312 (low)
- sso3:8443: 0.312 (low)
- mailsrv:22: 0.288 (low)
- mailweb:22: 0.288 (low)
- control:25: 0.096 (low)

## D. Replicas, the loopback rule and distance from the threshold

- The 8 records represent 5 roles (identical protocol and owner values). Reusing answers across replicas needs 15 owner answers instead of 26.
- Without the rule that a network-bound service cannot have E = 1 (E in {1..5}), Eq. 4 needs 26 owner answers.
- 7 of 8 scores lie within 0.12 of the threshold.
- Scan-only midpoint score 0.216, upper bound 1.000.
