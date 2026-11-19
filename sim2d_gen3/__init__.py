"""Generation 3 wrapper package (code name gen3; this package was called sim2d_gen2 before revision Gen.3.1).

Does not modify the sealed sim2d sources. The old import name ``sim2d_gen2`` still resolves through the
compatibility package of the same name, which warns once (see ``sim2d_gen2/__init__.py``).
"""
import os as _os

# Gen.3.1: the environment variables were MA_SLAM_GEN2_* before the rename. Honour them when the new name is unset.
_LEGACY_PREFIX = "MA_SLAM_GEN2_"
for _name, _value in list(_os.environ.items()):
    if _name.startswith(_LEGACY_PREFIX):
        _os.environ.setdefault("MA_SLAM_GEN3_" + _name[len(_LEGACY_PREFIX):], _value)
