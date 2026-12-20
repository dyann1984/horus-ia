"""HORUS V6 OSIRIS: an autonomous engineering work cycle on top of the V5 harness.

requirements -> inspection -> plan -> work (the model chooses PTAH calculations and ANUBIS writers) ->
deterministic deliverable verification -> repair -> AEGIS review -> repair -> verified delivery, with a
checkpoint after every model turn, phase time budgets, and recovery from failed model calls.

Enabled by HORUS_OSIRIS=1 (harness.py's entry point); without it the V5 cycle runs unchanged.
"""
