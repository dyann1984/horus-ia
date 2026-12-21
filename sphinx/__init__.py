"""SPHINX (mission 019): nothing leaves without passing the gate.

- `governor`: every model request is measured before it is sent and rebuilt until it fits the provider's
  tokens-per-minute limit; a request refused for its size is never sent again unchanged.
- `delivery`: a required file counts as delivered only when it was found, opened and hashed.
- `focus`: per-request savings taken from OSIRIS (missions 012-013) that work on their own.

Standard library only. Nothing here calls a model.
"""
