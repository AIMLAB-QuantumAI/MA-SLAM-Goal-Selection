"""Compatibility package: ``sim2d_gen2`` is the old name of ``sim2d_gen3`` (revision Gen.3.1).

Importing it warns once and makes every ``sim2d_gen2.<module>`` resolve to the same module object as
``sim2d_gen3.<module>`` (also for pickled objects that store the old module path). Remove it in a separate revision.
"""
import importlib
import importlib.abc
import importlib.util
import sys
import warnings

import sim2d_gen3 as _new

warnings.warn("sim2d_gen2 is the old name of sim2d_gen3 (revision Gen.3.1); import sim2d_gen3 instead",
              DeprecationWarning, stacklevel=2)

_OLD = __name__
_NEW = _new.__name__


class _AliasLoader(importlib.abc.Loader):
    def __init__(self, target: str):
        self._target = target

    def create_module(self, spec):
        return importlib.import_module(self._target)

    def exec_module(self, module):
        return None


class _AliasFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if not fullname.startswith(_OLD + "."):
            return None
        real = _NEW + fullname[len(_OLD):]
        try:
            if importlib.util.find_spec(real) is None:
                return None
        except (ImportError, ValueError):
            return None
        return importlib.util.spec_from_loader(fullname, _AliasLoader(real))


if not any(isinstance(f, _AliasFinder) for f in sys.meta_path):
    sys.meta_path.insert(0, _AliasFinder())
