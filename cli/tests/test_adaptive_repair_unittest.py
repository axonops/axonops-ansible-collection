import io
import unittest
from contextlib import redirect_stderr
from unittest import mock

from axonopscli.application import Application


class TestAdaptiveRepairOptions(unittest.TestCase):

    def run_repair(self, *options):
        """ Run the repair subcommand and return the payload posted to the server """
        axonops = mock.Mock()
        axonops.do_request.return_value = {
            "Ready": True, "NotReadyReason": "", "Active": True,
            "MaxConcurrentSegments": 4, "RepairAheadOfSchedule": True,
        }
        argv = ["--org", "demo", "--cluster", "demo-cluster", "--token", "x",
                "repair", "--enabled", *options]
        with mock.patch.object(Application, "get_axonops", return_value=axonops), \
                mock.patch("builtins.print"):
            Application().run(argv)
        posts = [c.kwargs["json_data"] for c in axonops.do_request.call_args_list if c.kwargs["method"] == "POST"]
        self.assertEqual(len(posts), 1)
        return posts[0]

    def test_auto_max_concurrent_segments_is_accepted(self):
        self.assertEqual(self.run_repair("--maxconcurrentsegments", "-1")["MaxConcurrentSegments"], -1)

    def test_explicit_max_concurrent_segments(self):
        self.assertEqual(self.run_repair("--maxconcurrentsegments", "8")["MaxConcurrentSegments"], 8)

    def test_repair_ahead_of_schedule_can_be_disabled(self):
        self.assertIs(self.run_repair("--repairaheadofschedule", "false")["RepairAheadOfSchedule"], False)

    def test_omitted_options_keep_the_current_settings(self):
        payload = self.run_repair("--segmentretries", "5")
        self.assertEqual(payload["MaxConcurrentSegments"], 4)
        self.assertIs(payload["RepairAheadOfSchedule"], True)

    def test_removed_table_parallelism_is_rejected(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.run_repair("--tableparallelism", "10")


if __name__ == "__main__":
    unittest.main()
