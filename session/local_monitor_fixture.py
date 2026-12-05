import json
import unittest

from tests.support import RadioCase


class LocalMonitorCase(RadioCase):
    use_process = True

    def take(self, key, lecture, ia=None, ib=None, *, first=1):
        binding = self.start(key, first_beat=first)
        quiet = [0] * len(lecture)
        self.populate(binding, lecture, quiet if ia is None else ia, quiet if ib is None else ib)
        return binding

    def issue_local(self, binding, start, end, listener="A", *, code=200):
        return self.invoke(self.source, "/local-monitor/issue", code=code, body={
            "recording_id": binding["recording_id"], "listener": listener,
            "start_beat": start, "end_beat": end,
        })

    def prepare(self, binding, start, end, listener="A"):
        reply = self.issue_local(binding, start, end, listener)
        self.assertEqual(reply["status"], "ok")
        package = reply["package"]
        for field, expected in {"recording_id": binding["recording_id"],
                                "listener": listener, "start_beat": start, "end_beat": end}.items():
            self.assertEqual(package[field], expected, field)
        self.assertIsInstance(package["body"], dict)
        received = self.receive_local(package)
        self.assertEqual(received["status"], "ok")
        self.assertEqual(received["package_id"], package["package_id"])
        return package, received["receipt_id"]

    def receive_local(self, package, *, code=200):
        return self.invoke(self.monitor, "/local-monitor/receive", body={"package": package}, code=code)

    def listen_local(self, receipt_id, values, before=0, *, code=200):
        return self.invoke(self.monitor, "/local-monitor/listen", code=code, body={
            "receipt_id": receipt_id, "local_samples": values, "previous_local_sample": before,
        })

    def expect_audio(self, prepared, values, expected, *, before=0):
        package, receipt_id = prepared
        reply = self.listen_local(receipt_id, values, before)
        for field, value in {
            "status": "ok", "receipt_id": receipt_id, "package_id": package["package_id"],
            "recording_id": package["recording_id"], "listener": package["listener"],
            "beats": list(range(package["start_beat"], package["end_beat"] + 1)), "samples": expected,
        }.items():
            self.assertEqual(reply[field], value, field)
        return reply


class BaselineCheck(LocalMonitorCase):
    def test_ordinary_receipt_after_reopen(self):
        binding = self.take("ordinary", [8, 8], first=7)
        package = self.issue(binding, 7, 8)["package"]
        receipt = self.receive(package)
        self.assertEqual(receipt["status"], "ok")
        self.source.close()
        self.monitor.reopen()
        reply = self.listen(binding, "A", 7, 8)
        self.assertEqual(reply["samples"], [8, 8])
        self.assertEqual(reply["beats"], [7, 8])
        self.assertEqual([row["receipt_id"] for row in reply["sources"]], [receipt["receipt_id"]] * 2)


class FeatureCheck(LocalMonitorCase):
    def test_offline_reopen(self):
        binding = self.take("offline", [8, 8], first=7)
        whole = self.prepare(binding, 7, 8)
        tail = self.prepare(binding, 8, 8)
        self.source.close()
        self.monitor.reopen()
        played = self.expect_audio(whole, [-6, 0], [-2, 4])
        clean = self.expect_audio(whole, [0, 0], [8, 8])
        edge = self.expect_audio(tail, [0], [4], before=-6)
        self.expect_audio(whole, [0, 0], [4, 8], before=-6)
        self.assertEqual(self.receive_local(whole[0])["receipt_id"], whole[1])
        print(json.dumps({"inserted": played, "quiet": clean, "single_beat": edge}, ensure_ascii=False))

    def test_equal_bodies_and_audible_differences(self):
        for lecture, input_value, expected in (
            ((30, 31, 32), -16, [-1, -1, 0]),
            (tuple(2 * (2**31 + value) for value in (10, 12, 9)), -2**31, [10, 10, 9]),
        ):
            with self.subTest(lecture=lecture):
                takes = [self.take(f"lecture-{value}", [value]) for value in lecture]
                items = [self.prepare(binding, 1, 1) for binding in takes]
                self.assertEqual(items[0][0]["body"], items[1][0]["body"])
                self.assertNotEqual(items[0][0]["body"], items[2][0]["body"])
                for item, sound in zip(items, expected, strict=True):
                    self.expect_audio(item, [input_value], [sound])
                    self.expect_audio(item, [2**31 - 1], [10])

    def test_frozen_listener_and_source_context(self):
        binding = self.take("voices", [-9] * 4, [6, 0, 0, 0], [0, 0, 6, 0])
        whole = self.prepare(binding, 1, 4)
        tail = self.prepare(binding, 4, 4)
        reader = self.prepare(binding, 1, 4, "C")
        self.expect_audio(whole, [0, 0, -6, 0], [-9, -9, -4, -4])
        self.expect_audio(tail, [0], [-4])
        self.expect_audio(reader, [0, 0, 0, 0], [6, 0, 6, 0])

    def test_waiting_and_request_errors(self):
        binding = self.start("waiting", first_beat=7)
        self.assert_waiting(self.issue_local(binding, 7, 7))
        for microphone, value in (("lc", 8), ("ia", 0), ("ib", 0)):
            self.record(binding, 8, microphone, value)
        self.assert_waiting(self.issue_local(binding, 8, 8))
        for microphone, value in (("lc", 8), ("ia", 0), ("ib", 0)):
            self.record(binding, 7, microphone, value)
        package, receipt_id = self.prepare(binding, 8, 8)
        other, _ = self.prepare(self.take("different", [0]), 1, 1)
        self.receive_local(package | {"body": other["body"]}, code=409)
        self.expect_audio((package, receipt_id), [0], [8])
        self.receive_local(package | {"body": None}, code=400)
        self.issue_local(binding, 8, 8, "unregistered", code=400)
        self.listen_local("unknown-receipt", [0], code=404)
        for values, before in (([], 0), ([0, 0], 0), ([2**31], 0), ([0], -2**31 - 1),
                               ([True], 0), ([0], 1.5)):
            with self.subTest(values=values, before=before):
                self.listen_local(receipt_id, values, before, code=400)

    def assert_waiting(self, reply):
        self.assertEqual(reply["status"], "waiting")
        self.assertNotIn("package", reply)


if __name__ == "__main__":
    unittest.main()
