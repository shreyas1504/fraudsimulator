"""contracts: the only code shared between the product, the lab and the app.

JSON Schemas live in ``contracts/schemas`` and are hash-locked by ``schemas.lock.json``.
Changing a contract needs a request to the integrator (``.agents/requests.md``) and a bump of
``CONTRACT_VERSION``. Tracks code against these types; they never import each other.
"""

CONTRACT_VERSION = "1.1.0"
SCHEMA_VERSION = "1.0"  # version of the data documents (Mandate, events, envelopes)
