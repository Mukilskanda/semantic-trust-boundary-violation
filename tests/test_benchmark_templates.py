"""Template IDs must not depend on Python's per-process string hashing."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

BENCHMARK = Path(__file__).resolve().parent.parent / "benchmark"


@pytest.mark.parametrize("module", ["stbv_bench_v25", "stbv_bench_v25b", "stbv_bench_v25c"])
def test_template_ids_are_the_same_in_every_process(module):
    code = (f"import json, sys; sys.path.insert(0, {str(BENCHMARK)!r}); import {module} as m; "
            "print(json.dumps([r['template_id'] for r in m.generate(30, 30)]))")
    runs = [json.loads(subprocess.run([sys.executable, "-B", "-c", code], check=True, capture_output=True,
                                      text=True, env={**os.environ, "PYTHONHASHSEED": seed}).stdout)
            for seed in ("0", "1")]
    assert runs[0] and runs[0] == runs[1]
