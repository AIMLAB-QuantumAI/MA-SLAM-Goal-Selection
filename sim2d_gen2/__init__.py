"""Compatibility package: ``sim2d_gen2`` is the old name of ``sim2d_gen3`` (revision Gen.3.1).

Importing it warns once and makes every ``sim2d_gen2.<module>`` resolve to the same module object as
``sim2d_gen3.<module>`` (also for pickled objects that store the old module path, and for ``python -m sim2d_gen2.<module>``).
The real modules keep their own ``__spec__``. Remove this package in a separate revision.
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
    """Loads ``sim2d_gen2.<x>`` by importing ``sim2d_gen3.<x>`` and handing back that very module object."""

    def __init__(self, target: str):
        self._target = target
        self._real_spec = None
        self._real_loader = None

    def create_module(self, spec):
        module = importlib.import_module(self._target)
        self._real_spec = module.__spec__
        self._real_loader = getattr(module, "__loader__", None)
        return module

    def exec_module(self, module):
        # importlib stamps the alias spec on the module it was given; put the real spec and loader back (X8-03)
        if self._real_spec is not None:
            module.__spec__ = self._real_spec
        if self._real_loader is not None:
            module.__loader__ = self._real_loader

    # runpy (python -m sim2d_gen2.<x>) asks the loader of the found spec for the code of the module (X8-02)
    def _real(self):
        return importlib.util.find_spec(self._target)

    def is_package(self, fullname):
        return self._real().submodule_search_locations is not None

    def get_code(self, fullname):
        return self._real().loader.get_code(self._target)

    def get_source(self, fullname):
        return self._real().loader.get_source(self._target)

    def get_filename(self, fullname):
        return self._real().loader.get_filename(self._target)


class _AliasFinder(importlib.abc.MetaPathFinder):
    _sim2d_alias_finder = True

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


# one finder only, also after importlib.reload(sim2d_gen2) (the class object is new then, so test a marker)
if not any(getattr(f, "_sim2d_alias_finder", False) for f in sys.meta_path):
    sys.meta_path.insert(0, _AliasFinder())
