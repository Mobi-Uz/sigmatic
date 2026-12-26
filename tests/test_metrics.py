import time
import unittest
from sigmatic.metrics import Counter, Gauge, Histogram, Summary, MetricType


class TestMetrics(unittest.TestCase):
    def test_counter_increment(self):
        c = Counter("http_requests", "Request count")
        self.assertEqual(c.get(), 0.0)

        c.inc(1, labels={"method": "GET"})
        c.inc(2, labels={"method": "GET"})
        c.inc(5, labels={"method": "POST"})

        self.assertEqual(c.get({"method": "GET"}), 3.0)
        self.assertEqual(c.get({"method": "POST"}), 5.0)

        snapshot = c.snapshot()
        self.assertEqual(len(snapshot), 2)

    def test_counter_negative_raises(self):
        c = Counter("test")
        with self.assertRaises(ValueError):
            c.inc(-1)

    def test_gauge_operations(self):
        g = Gauge("memory_bytes", "Memory usage")
        g.set(100.0, labels={"instance": "app-1"})
        self.assertEqual(g.get({"instance": "app-1"}), 100.0)

        g.inc(50.0, labels={"instance": "app-1"})
        self.assertEqual(g.get({"instance": "app-1"}), 150.0)

        g.dec(20.0, labels={"instance": "app-1"})
        self.assertEqual(g.get({"instance": "app-1"}), 130.0)

        snapshot = g.snapshot()
        self.assertEqual(len(snapshot), 1)
        self.assertEqual(snapshot[0]["value"], 130.0)

    def test_histogram_observations(self):
        h = Histogram("request_latency", buckets=[0.1, 0.5, 1.0])
        h.observe(0.05, labels={"path": "/home"})
        h.observe(0.4, labels={"path": "/home"})
        h.observe(0.8, labels={"path": "/home"})

        snapshot = h.snapshot()
        self.assertEqual(len(snapshot), 1)
        entry = snapshot[0]
        self.assertEqual(entry["count"], 3)
        self.assertAlmostEqual(entry["sum"], 1.25)
        self.assertEqual(entry["buckets"]["0.1"], 1)
        self.assertEqual(entry["buckets"]["0.5"], 2)
        self.assertEqual(entry["buckets"]["1.0"], 3)
        self.assertEqual(entry["buckets"]["+inf"], 3)

    def test_summary_sliding_window(self):
        now = time.time()
        s = Summary("db_query_time", window_seconds=10.0)
        s.observe(0.1, timestamp=now - 15.0)
        s.observe(0.2, timestamp=now - 5.0)
        s.observe(0.4, timestamp=now - 1.0)

        samples = s.get_samples(current_time=now)
        self.assertEqual(samples, [0.2, 0.4])

        snapshot = s.snapshot(current_time=now)
        self.assertEqual(len(snapshot), 1)
        entry = snapshot[0]
        self.assertEqual(entry["count"], 2)
        self.assertAlmostEqual(entry["sum"], 0.6)
        self.assertAlmostEqual(entry["mean"], 0.3)
        self.assertAlmostEqual(entry["min"], 0.2)
        self.assertAlmostEqual(entry["max"], 0.4)


if __name__ == "__main__":
    unittest.main()
