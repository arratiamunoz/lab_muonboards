from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis" / "scans"))
import scan_metrics
from janus import headless_checkpoint as headless

class ScanTests(unittest.TestCase):
    def test_strict_coincidence_not_sum_of_hits(self):
        self.assertEqual(scan_metrics.tail_count([[200, 99], [121, 122], [123, 120]], [20, 20]), 1)

    def test_weighting_and_coverage(self):
        self.assertAlmostEqual(scan_metrics.score([6]*28, [24]*28), 12)
        self.assertTrue(scan_metrics.np.isnan(scan_metrics.score([6]*27, [24]*28)))
        self.assertEqual(scan_metrics.weighted_score(12, 10), 6)

    def test_pedestal_core_excludes_large_pulse(self):
        mean, sigma, count = scan_metrics.core(scan_metrics.np.array([19, 20, 21, 500]))
        self.assertEqual((mean,count),(20,3))
        self.assertAlmostEqual(sigma,(2./3.)**.5)

    def test_held_status_file_and_non_lock_error(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"status.json"
            p.write_text('{"mode":"old"}')
            real=headless.os.replace
            exc=PermissionError("sharing violation")
            exc.winerror=32
            with mock.patch.object(headless.time,"sleep"), mock.patch.object(headless.os,"replace",side_effect=[exc,exc,None]) as replace:
                headless.atomic_json(p,{"mode":"new"})
                self.assertEqual(replace.call_count,3)
            with mock.patch.object(headless.os,"replace",side_effect=PermissionError("other")):
                with self.assertRaises(PermissionError):
                    headless.atomic_json(p,{"mode":"new"})
            self.assertEqual(json.loads(p.read_text()),{"mode":"old"})
            self.assertEqual(list(Path(d).iterdir()),[p])
            real_replace=real
            def publish(source,destination):
                return real_replace(source,destination)
            with mock.patch.object(headless.os,"replace",side_effect=publish):
                headless.atomic_json(p,{"mode":"new"})
            self.assertEqual(json.loads(p.read_text()),{"mode":"new"})

    def test_resume_and_never_cycle_inside_pair(self):
        profiles=[dict(bias_setpoint_v=v,hg_gain=24,lg_gain=60) for v in (27.,27.5,28.)]
        known=[dict(**profiles[0],run=1,pair_index=1,trigger_source="PTRG")]
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        s=headless.remaining_steps(profiles, known, deadline=now+timedelta(seconds=500),now=now,tlogic_s=180,overhead_s=20)
        self.assertEqual([(x.pair,x.mode,x.cycle_before) for x in s],
                         [(1,"TLOGIC",True),(2,"PTRG",True),(2,"TLOGIC",False)])
