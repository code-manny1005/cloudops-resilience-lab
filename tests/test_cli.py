import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

class CLITests(unittest.TestCase):
    def test_end_to_end_fresh_database(self):
        env={**os.environ,"PYTHONPATH":str(Path("src").resolve())}
        with tempfile.TemporaryDirectory() as td:
            cmd=[sys.executable,"-m","cloudops","--db",str(Path(td)/"demo.db")]
            run=subprocess.run(cmd+["demo"],env=env,capture_output=True,text=True,check=True)
            data=json.loads(run.stdout)
            self.assertEqual(data["stored_events"],6)
            self.assertEqual(data["dead_letter"],1)
            self.assertEqual(data["done"],7)
            self.assertEqual(data["severities"],{"info":2,"warning":1,"high":2,"critical":1})
            again=subprocess.run(cmd+["events","edge-api","--limit","2"],env=env,
                                 capture_output=True,text=True,check=True)
            self.assertEqual(len(json.loads(again.stdout)),2)
