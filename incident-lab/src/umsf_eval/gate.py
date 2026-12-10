"""Three-valued coverage-aware group gate (paper Eqs. (1)-(2)).

For zone or site g with roster size N, n eligible (current) devices and m persistent individual
flags among them:

    C = n / N,    p = m / n

    G = NO_ROSTER       if the roster is unavailable or N = 0
        INSUFFICIENT    if n < n_min  or  C < C_min           (evidence gate closed)
        GROUP_EVENT     if m >= m_min and p >= theta          (gate open, event condition holds)
        NO_GROUP_EVENT  otherwise                             (gate open, event condition fails)

This separates "insufficient evidence" from "no event": a binary indicator
A = 1{n >= n_min and C >= C_min and m >= m_min and p >= theta} is 0 in both cases. The same
logic is implemented in UMSF Incident AI Agent Lab (``umsf_agent.physio_rules.group_gate`` and
``decide``: ``gate_available`` false -> ``insufficient_monitoring_evidence``). The urgent pathway
(SOS, help request) is independent of G.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import ceil
from typing import Optional

NO_ROSTER = "no_roster"
INSUFFICIENT = "insufficient_group_evidence"
GROUP_EVENT = "possible_group_event"
NO_GROUP_EVENT = "no_group_event_under_adequate_coverage"
OUTCOMES = (NO_ROSTER, INSUFFICIENT, GROUP_EVENT, NO_GROUP_EVENT)


@dataclass(frozen=True)
class GateParams:
    n_min: int = 6
    c_min: float = 0.70
    m_min: int = 3
    theta: float = 0.30


def _f(x) -> Fraction:
    return Fraction(str(x))


def gate_open(n: int, N: Optional[int], p: GateParams) -> bool:
    """Evidence part of the gate: enough current devices in absolute and relative terms."""
    if not N:
        return False
    return n >= p.n_min and Fraction(n, N) >= _f(p.c_min)


def group_outcome(n: int, m: int, N: Optional[int], p: GateParams) -> str:
    if N is None or N <= 0:
        return NO_ROSTER
    if not 0 <= m <= n <= N:
        raise ValueError(f"need 0 <= m <= n <= N, got m={m}, n={n}, N={N}")
    if not gate_open(n, N, p):
        return INSUFFICIENT
    if m >= p.m_min and Fraction(m, n) >= _f(p.theta):
        return GROUP_EVENT
    return NO_GROUP_EVENT


def min_current_required(N: int, p: GateParams) -> int:
    """Smallest n that opens the gate: max(n_min, ceil(C_min * N))."""
    return max(p.n_min, ceil(_f(p.c_min) * N))


def min_flags_required(n: int, p: GateParams) -> int:
    """Smallest m that signals a group event when the gate is open: max(m_min, ceil(theta * n))."""
    return max(p.m_min, ceil(_f(p.theta) * n))
