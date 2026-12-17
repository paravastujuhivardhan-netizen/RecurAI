"""All fixtures are synthetic. The Hindsight endpoint below is an HTTP test double."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import make_server
from engine import investigate, history, ISSUES, POLICY, POLICY_ID, save_review
from memory import LocalMemory, HindsightMemory, MemoryUnavailable


def sample(index=0, **fields):
    return {"report": ISSUES[index].report, "platform": "Android", "build": "2.5",
            "account": "signed in", "minutes": "1", **fields}


class LocalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "test.db"
        self.store = LocalMemory(self.db)
        self.store.retain(history())

    def decision(self, **options):
        return investigate(self.store, sample(**options))["decision"]

    def test_fresh_store(self):
        fresh = LocalMemory(self.db.with_name("new.db"))
        self.assertEqual(investigate(fresh, sample())["decision"], "Need more evidence")

    def test_three_workflows(self):
        for index, issue in enumerate(ISSUES):
            result = investigate(self.store, sample(index))
            self.assertEqual(result["decision"], "Possible regression")
            self.assertEqual(result["issue"]["key"], issue.key)
            self.assertNotIn(issue.key, result["query"])

    def test_retain_is_idempotent(self):
        self.store.retain(history())
        facts = self.store.recall("cart")
        self.assertEqual(len(facts), 1)

    def test_new_session(self):
        self.assertEqual(investigate(LocalMemory(self.db), sample())["issue"]["key"], "BUG-1042")

    def test_guest_before_after(self):
        self.assertEqual(self.decision(account="guest", minutes="45"), "Possible regression")
        self.store.retain({POLICY_ID: POLICY})
        self.assertEqual(self.decision(account="guest", minutes="45"), "Expected guest expiry")
        self.assertEqual(self.decision(account="signed in", minutes="45"), "Possible regression")

    def test_boundary(self):
        self.store.retain({POLICY_ID: POLICY})
        self.assertEqual(self.decision(account="guest", minutes="29"), "Possible regression")
        self.assertEqual(self.decision(account="guest", minutes="30"), "Expected guest expiry")

    def test_versions(self):
        self.assertEqual(self.decision(build="v2.2.9"), "Earlier build")
        self.assertEqual(self.decision(build="2.10"), "Possible regression")
        self.assertEqual(self.decision(build=""), "Ask for build")
        with self.assertRaises(ValueError):
            self.decision(build="2.n")

    def test_missing_details(self):
        self.assertEqual(self.decision(account="unknown"), "Ask about account")
        self.assertEqual(self.decision(account="guest", minutes=""), "Check inactivity")
        self.assertEqual(self.decision(platform="iOS"), "Check platform")

    def test_unrelated(self):
        self.assertEqual(self.decision(report="Avatar unavailable on profile"), "Need more evidence")
        self.assertEqual(self.decision(report="Cart icon is misaligned"), "Check the trigger")
        self.assertEqual(self.decision(report="Card payment declined"), "Check the symptom")

    def test_note_round_trip(self):
        record = save_review(self.store, {"key": "BUG-1042", "note": "Check cart ID after resuming."})
        self.assertIn(record["id"], [r["id"] for r in LocalMemory(self.db).recall("cart")])

    def test_no_trust_in_note_as_fix(self):
        fresh = LocalMemory(self.db.with_name("notes.db"))
        save_review(fresh, {"key": "BUG-1042", "note": "Cart bug is definitely back."})
        self.assertIsNone(investigate(fresh, sample())["issue"])

    def test_api_rejects_unrelated_site(self):
        with make_server(self.store, 0) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                req = Request(f"http://127.0.0.1:{server.server_port}/api/history", b"{}",
                              {"Origin": "https://example.com", "Content-Type": "application/json"})
                with self.assertRaises(HTTPError) as error:
                    urlopen(req, timeout=5)
                self.assertEqual(error.exception.code, 403)
            finally:
                server.shutdown()


class MemoryStub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.events.append((self.path, body, self.headers.get("Authorization")))
        code, reply = self.server.replies.pop(0)
        self.send_response(code)
        self.end_headers()
        self.wfile.write(json.dumps(reply).encode())


class HindsightContractTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), MemoryStub)
        self.server.events, self.server.replies = [], []
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .01}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        base = f"http://127.0.0.1:{self.server.server_port}"
        self.store = HindsightMemory(base, "recur-unit", "unit-test")

    def test_retain_recall_reflect(self):
        self.server.replies.extend([
            (200, {"success": True, "items_count": 3, "async": False}),
            (200, {"results": [{"text": "Saved cart fix", "document_id": "recur-bug-1042"}]}),
            (200, {"text": "Trace the cart ID."})])
        self.store.retain(history())
        result = investigate(self.store, sample(reflect=True))
        self.assertEqual(result["suggestion"], "Trace the cart ID.")
        self.assertEqual(result["decision"], "Possible regression")
        calls = self.server.events
        self.assertEqual([c[0] for c in calls], ["/v1/default/banks/recur-unit/" + p
                                                 for p in ["memories", "memories/recall", "reflect"]])
        self.assertFalse(calls[0][1]["async"])
        self.assertEqual(calls[0][2], "Bearer unit-test")
        self.assertEqual(calls[1][1]["query"], result["query"])

    def test_no_synthetic_match_on_empty_recall(self):
        self.server.replies.append((200, {"results": []}))
        self.assertIsNone(investigate(self.store, sample())["issue"])

    def test_failure_no_fallback(self):
        self.server.replies.append((401, {"error": "not authorized"}))
        with self.assertRaises(MemoryUnavailable):
            investigate(self.store, sample())

    def test_partial_write_is_reported(self):
        self.server.replies.append((200, {"success": True, "items_count": 1, "async": False}))
        with self.assertRaises(MemoryUnavailable):
            self.store.retain(history())

    def test_reflect_failure_preserves_evidence(self):
        self.server.replies.extend([
            (200, {"results": [{"text": "Previous incident", "document_id": "recur-bug-1042"}]}),
            (503, {})])
        result = investigate(self.store, sample(reflect=True))
        self.assertEqual(result["decision"], "Possible regression")
        self.assertIn("warning", result)
        self.assertNotIn("suggestion", result)

    def test_reject_unsafe_config(self):
        with self.assertRaises(ValueError):
            HindsightMemory("http://example.com", "recur-unit")
        with self.assertRaises(ValueError):
            HindsightMemory("https://example.com", "../other")
