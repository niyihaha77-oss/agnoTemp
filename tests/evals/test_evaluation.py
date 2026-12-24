import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch

from tests.__main__ import main
from tests.evals.evaluation import evaluate
from tests.integration.test_smoke import entry, response


class EvaluationTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.root / "probe.jsonl"
        self.row = {
            "id": "case_a",
            "input": {"text": "never-log"},
            "expected": {"ok": True},
        }

    def evaluate(self, rows, value=True, **options):
        self.file.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
        with patch("tests.evals.evaluation.local_service") as service:
            service.return_value = (
                lambda path, payload: response({"ok": value}),
                {"probe": entry("probe")},
                set(),
            )
            evaluate(7777, "probe", self.root, **options)

    def test_exact_result_and_latency_without_payload(self):
        with redirect_stdout(io.StringIO()) as output:
            self.evaluate([self.row])
        self.assertIn("case_a", output.getvalue())
        self.assertIn("ms", output.getvalue())
        self.assertIn("仅 JSON · 通过 1/1", output.getvalue())
        self.assertNotIn("never-log", output.getvalue())
        with (
            redirect_stdout(io.StringIO()) as failure,
            self.assertRaisesRegex(RuntimeError, "case_a"),
        ):
            self.evaluate([self.row], 1)
        self.assertIn("失败", failure.getvalue())
        self.assertIn("通过用例中位数 无", failure.getvalue())
        self.assertNotIn("never-log", failure.getvalue())

    def test_delivery_is_additional_and_cannot_override_a_json_failure(self):
        verify = Mock(return_value=True)
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, "case_a"):
            self.evaluate([self.row], 1, verify_delivery=verify)
        verify.assert_not_called()

    def test_batch_counts_only_confirmed_deliveries_and_times_the_final_check(self):
        checks = {"ready": (0.25, True), "broken": (1, False), "pending": (2, None)}
        rows = [{**self.row, "id": key} for key in checks]
        now = 0.0

        def verify(request, case_id, result):
            nonlocal now
            duration, accepted = checks[case_id]
            now += duration
            return accepted

        with (
            patch("tests.evals.evaluation.perf_counter", side_effect=lambda: now),
            redirect_stdout(io.StringIO()) as output,
            self.assertRaisesRegex(RuntimeError, "broken, pending"),
        ):
            self.evaluate(rows, verify_delivery=verify)
        report = output.getvalue()
        self.assertIn("broken · 交付失败", report)
        self.assertIn("pending · 交付未验证", report)
        self.assertIn("JSON 与交付 · 通过 1/3", report)
        self.assertIn("失败 1 · 未验证 1", report)
        self.assertIn("批次 3250.0 ms", report)
        self.assertIn("通过用例中位数 250.0 ms", report)
        self.assertIn("JSON 0.0 ms · 交付检查 250.0 ms", report)
        self.assertIn("有效吞吐量 0.308 次/秒", report)
        self.assertNotIn("never-log", report)

    def test_concurrent_requests_stay_paired_and_only_posts_get_the_slow_budget(self):
        rows = [
            {"id": key, "input": {"text": key}, "expected": {"value": key}}
            for key in ("first", "second", "third", "fourth")
        ]
        self.file.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
        overlap = Barrier(2, timeout=5)
        seen = []

        def request(req, timeout):
            if req.data is None:
                self.assertEqual(timeout, 10)
                if req.selector == "/api/health":
                    return response({"status": "ok", "provider": "local", "auth_required": False})
                return response([entry("probe")])
            self.assertEqual(timeout, 45)
            key = json.loads(req.data)["text"]
            seen.append(key)
            overlap.wait()
            reply = response({"value": key})
            reply.headers.replace_header(
                "X-Correlation-ID", "f" * 32 if key == "first" else "never-log"
            )
            return reply

        with (
            patch("tests.integration.smoke.build_opener") as client,
            redirect_stdout(io.StringIO()) as output,
        ):
            client.return_value.open.side_effect = request
            evaluate(7777, "probe", self.root, concurrency=2, run_timeout=45)
        self.assertCountEqual(seen, [row["id"] for row in rows])
        self.assertIn("通过 4/4", output.getvalue())
        self.assertIn("并发上限 2", output.getvalue())
        self.assertIn("correlation_id=" + "f" * 32, output.getvalue())
        self.assertNotIn("never-log", output.getvalue())

    def test_interrupted_batch_waits_for_inflight_work_without_resubmitting(self):
        rows = [{**self.row, "id": key} for key in ("first", "second", "unsent")]
        checks = []
        overlap = Barrier(2, timeout=5)

        def verify(request, case_id, result):
            checks.append(case_id)
            overlap.wait()
            raise TimeoutError("never-log")

        with (
            redirect_stdout(io.StringIO()) as output,
            self.assertRaisesRegex(RuntimeError, "交付检查异常.*TimeoutError") as error,
        ):
            self.evaluate(rows, verify_delivery=verify, concurrency=2)
        self.assertCountEqual(checks, ["first", "second"])
        self.assertNotIn("never-log", str(error.exception) + output.getvalue())
        self.assertNotIn("有效吞吐量", output.getvalue())

    def test_invalid_load_or_timeout_never_contacts_service(self):
        for flag, value in (
            ("--concurrency", "0"),
            ("--concurrency", "17"),
            ("--run-timeout", "3601"),
        ):
            with (
                self.subTest(flag=flag, value=value),
                patch("sys.argv", ["tests", "eval", "probe", flag, value]),
                patch("tests.evals.evaluation.local_service") as service,
                redirect_stderr(io.StringIO()) as errors,
                self.assertRaises(SystemExit) as failure,
            ):
                main()
            self.assertEqual(failure.exception.code, 2)
            self.assertIn("应在", errors.getvalue())
            service.assert_not_called()

    def test_delivery_error_stops_without_retrying_or_printing_private_details(self):
        verify = Mock(side_effect=TimeoutError("never-log"))
        with (
            redirect_stdout(io.StringIO()) as output,
            self.assertRaisesRegex(RuntimeError, "case_a.*TimeoutError") as error,
        ):
            self.evaluate([self.row, {**self.row, "id": "next"}], verify_delivery=verify)
        verify.assert_called_once()
        self.assertNotIn("never-log", str(error.exception) + output.getvalue())
        self.assertNotIn("通过", output.getvalue())

    def test_bad_dataset_rejected_before_running(self):
        for rows in (
            [],
            [self.row, self.row],
            [{"input": "text"}],
            [{**self.row, "expected": None}],
        ):
            with self.subTest(rows=rows), self.assertRaises(RuntimeError):
                self.evaluate(rows)
        with self.assertRaises(RuntimeError):
            evaluate(7777, "../probe", self.root)

    def test_rejects_reserved_ids_before_opening_a_dataset(self):
        for key in ("secret", "secrets", "credentials", "test_agent"):
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError, "入口 ID 无效"):
                evaluate(7777, key, self.root)

    def test_paid_or_authenticated_instance_is_not_invoked(self):
        self.file.write_text(json.dumps(self.row), encoding="utf-8")
        for provider, auth in (("openai", False), ("local", True)):
            with (
                self.subTest(provider=provider),
                patch("tests.integration.smoke.build_opener") as client,
                self.assertRaisesRegex(RuntimeError, "local"),
            ):
                client.return_value.open.return_value = response(
                    {"status": "ok", "provider": provider, "auth_required": auth}
                )
                evaluate(7777, "probe", self.root)
            client.return_value.open.assert_called_once()
