"""End-to-end kill-switch test: AGENTWARE_KILL=1 must exit with code 3
before any searching happens (stdlib unittest, runs main.py as a
subprocess exactly the way a judge would)."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


class TestKillSwitch(unittest.TestCase):
    def test_env_kill_switch_exits_3(self):
        env = dict(os.environ, AGENTWARE_KILL="1")
        proc = subprocess.run(
            [sys.executable, str(REPO / "src" / "main.py"),
             "--topic", "kill switch test"],
            cwd=REPO, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 3)
        self.assertIn("Kill switch", proc.stdout)

    def test_kill_switch_predicate(self):
        sys.path.insert(0, str(REPO / "src"))
        import main as agent_main
        with unittest.mock.patch.dict(os.environ, {"AGENTWARE_KILL": "1"}):
            self.assertTrue(agent_main.kill_switch_active())
        with unittest.mock.patch.dict(os.environ, {"AGENTWARE_KILL": "0"}):
            if not (REPO / "STOP").exists():
                self.assertFalse(agent_main.kill_switch_active())


if __name__ == "__main__":
    unittest.main()
