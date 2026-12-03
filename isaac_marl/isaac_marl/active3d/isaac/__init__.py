"""OWNER: TERRA — Isaac backend isolation, contract C7 (stub; not implemented).

This is the ONLY subtree permitted to ``import isaaclab`` / ``isaacsim`` / ``omni`` / ``pxr``.
Implement the ``IsaacBackend`` protocol, ``NullIsaacBackend`` (default no-op), and ``make_backend``
in ``backend.py`` here, per ``docs/agents/contracts/C7_isaac_backend.md``. ENVOY/PILOT/SCRIBE inject
an ``IsaacBackend`` (default ``NullIsaacBackend``) so they need no Isaac install.

Until implemented, any attribute access raises ``NotImplementedError``.
"""

__all__: list = []


def __getattr__(name: str):
    raise NotImplementedError(
        "active3d.isaac is a stub owned by TERRA; implement backend.py per contract C7 "
        "(docs/agents/contracts/C7_isaac_backend.md)"
    )
