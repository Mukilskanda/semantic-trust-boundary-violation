"""Copies of one broadcast at two receivers must not look like a replay."""
import json
import subprocess
import sys
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "papers/revision/veremi_mbd.py"


def test_each_receiver_has_its_own_history(tmp_path):
    def broadcast(i, moving):
        x = 100.0 + (10.0 * i if moving else 0.0)
        return {"type": 3, "rcvTime": 50.0 + i, "sendTime": 50.0 + i, "sender": 11 if moving else 13,
                "senderPseudo": 7 if moving else 8, "messageID": i, "pos": [x, 50.0, 0.0],
                "spd": [10.0, 0.0, 0.0], "hed": [1.0, 0.0, 0.0]}

    archive = tmp_path / "trace.zip"
    lines = "\n".join(json.dumps(broadcast(i, moving)) for i in range(20) for moving in (True, False))
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("run/traceJSON-1-11-A0-50-0.json", lines)  # two receivers hear the same broadcasts
        z.writestr("run/traceJSON-2-13-A1-50-0.json", lines)  # vehicle 13 claims 10 m/s but never moves
    output = tmp_path / "out.json"
    subprocess.run([sys.executable, "-B", str(SCRIPT), str(archive), str(output)], check=True, capture_output=True)
    report = json.loads(output.read_text())
    assert report["honest_messages"] == 40
    assert report["attacks"]["ConstPos"]["message"]["fpr"] == 0.0
    assert report["attacks"]["ConstPos"]["message"]["recall"] > 0.8
