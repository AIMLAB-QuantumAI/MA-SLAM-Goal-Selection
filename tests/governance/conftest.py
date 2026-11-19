"""거버넌스 시험 공용: 임시 폴더에 가짜 세대 구조를 가진 git 저장소를 만든다(실제 저장소는 건드리지 않는다)."""
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
GOV = HERE.parents[1] / "scripts" / "governance"
for p in (str(GOV), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from helpers_gov import REAL_NAMING, Synth, code, md, nb, synth_registry  # noqa: E402,F401


@pytest.fixture
def synth(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    s = Synth(root)
    s.git("init", "-q")
    s.git("config", "user.email", "t@example.invalid")
    s.git("config", "user.name", "t")
    s.git("config", "core.autocrlf", "false")
    s.set_registry(synth_registry())
    s.write("generations/naming.json", REAL_NAMING.read_text(encoding="utf-8"))
    s.write("lib/__init__.py", "")
    s.write("lib/core.py", "def f():\n    return 1\n")
    s.write("scripts/old_tool.py", "import lib.core\n")
    s.write("tests/test_old_tool.py", "import old_tool\n")
    s.write("notebooks/01_old.ipynb", nb([md("# old"), code("import old_tool\n")]))
    s.write("scripts/gen2/train_alpha.py", "import lib.core\n")
    s.write("scripts/gen3/train_beta.py", "from lib import core\n")
    s.write("docs/readme.md", "문서\n")
    s.commit()
    import freeze_manifest
    assert freeze_manifest.main(["--root", str(root), "--owner", "gen1", "--owner", "shared_sealed", "--write"]) == 0
    s.commit("chore: Freeze")
    return s
