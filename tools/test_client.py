"""Standalone tests for the signed client (no Odoo needed): python3 tools/test_client.py"""

import hashlib
import hmac
import importlib.util
import pathlib
import unittest
import urllib.parse

spec = importlib.util.spec_from_file_location(
	"hadir_client", pathlib.Path(__file__).parent.parent / "hadir_erpnext/hadir_client.py"
)
hc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hc)


class ClientTest(unittest.TestCase):
	def test_signature_is_the_api_v1_string(self):
		expected = (
			"sha256="
			+ hmac.new(
				b"s3cret", b"1700000000.POST./api/v1/hadir/messaging/ping.", hashlib.sha256
			).hexdigest()
		)
		self.assertEqual(
			hc.sign("s3cret", "1700000000", "post", "/api/v1/hadir/messaging/ping", ""), expected
		)

	def test_refuses_to_run_without_a_key(self):
		with self.assertRaises(hc.HadirError):
			hc.HadirClient("", "x")

	def test_request_signs_the_path_and_the_exact_body(self):
		seen = {}

		class Fake:
			def __enter__(self):
				return self

			def __exit__(self, *a):
				return False

			def read(self):
				return b'{"message":{"id":1}}'

		def fake_urlopen(req, timeout):
			seen["req"] = req
			return Fake()

		original = hc.urllib.request.urlopen
		hc.urllib.request.urlopen = fake_urlopen
		try:
			answer = hc.HadirClient("hdr_key", "s3cret").send_message(
				inbox_id=3, to="+966500000000", text="مرحبا"
			)
		finally:
			hc.urllib.request.urlopen = original
		req = seen["req"]
		body = req.data.decode()
		ts = req.get_header("X-hadir-timestamp")
		expected = hc.sign("s3cret", ts, "POST", "/api/v1/hadir/messaging/messages", body)
		self.assertEqual(req.get_header("X-hadir-signature"), expected)
		self.assertEqual(req.get_header("User-agent"), "hadir-erpnext/0.3.0")
		self.assertIn("Idempotency-key", dict(req.header_items()))
		self.assertEqual(answer, {"message": {"id": 1}})
		self.assertNotIn("conversation_id", body)


class PairingTest(unittest.TestCase):
	def test_pair_is_unsigned_and_paired_calls_are_signed(self):
		seen = []

		def transport(method, url, headers, raw):
			seen.append((method, url, headers, raw))
			return {"pairing_id": "hep_x", "secret": "hes_y"}

		answer = hc.pair("https://engine.test/", {"code": "HEP-ABCDEFGH"}, transport)
		self.assertEqual(answer["secret"], "hes_y")
		_method, url, headers, raw = seen[0]
		self.assertEqual(url, "https://engine.test/api/v1/hadir/erpnext/pair")
		self.assertNotIn("X-Hadir-Signature", headers)

		client = hc.PairedClient("https://engine.test", "hep_x", "hes_y")
		client.request("PUT", "/api/v1/hadir/erpnext/members", {"members": []}, transport)
		_method, url, headers, raw = seen[1]
		self.assertEqual(headers["X-Hadir-Pairing"], "hep_x")
		self.assertEqual(
			headers["X-Hadir-Signature"],
			hc.sign("hes_y", headers["X-Hadir-Timestamp"], "PUT", "/api/v1/hadir/erpnext/members", raw),
		)

	def test_unpaired_client_refuses(self):
		with self.assertRaises(hc.HadirError):
			hc.PairedClient("https://engine.test", "", "")

	def test_verify_checks_secret_body_and_window(self):
		sig = hc.sign("hes_y", "1700000000", "POST", "/api/method/hadir_erpnext.api.sync_members", "{}")
		self.assertTrue(
			hc.verify(
				"hes_y",
				"1700000000",
				sig,
				"POST",
				"/api/method/hadir_erpnext.api.sync_members",
				"{}",
				now=1700000100,
			)
		)
		self.assertFalse(
			hc.verify(
				"hes_y",
				"1700000000",
				sig,
				"POST",
				"/api/method/hadir_erpnext.api.sync_members",
				"{ }",
				now=1700000100,
			)
		)
		self.assertFalse(
			hc.verify(
				"other",
				"1700000000",
				sig,
				"POST",
				"/api/method/hadir_erpnext.api.sync_members",
				"{}",
				now=1700000100,
			)
		)
		self.assertFalse(
			hc.verify(
				"hes_y",
				"1700000000",
				sig,
				"POST",
				"/api/method/hadir_erpnext.api.sync_members",
				"{}",
				now=1700000400,
			)
		)


ROOT = pathlib.Path(__file__).parent.parent


class SecurityTest(unittest.TestCase):
	def test_only_hadirs_own_address(self):
		self.assertEqual(hc.hadir_base(None), "https://app.hadir.chat")
		self.assertEqual(hc.hadir_base(None, None, "/api/v1/hadir"), "https://app.hadir.chat/api/v1/hadir")
		for bad in ("https://evil.example", "http://app.hadir.chat", "https://app.hadir.chat.evil.example"):
			with self.assertRaises(hc.HadirError):
				hc.hadir_base(bad)

	def test_without_a_test_address_only_app_hadir_chat_is_called(self):
		calls = []

		def transport(method, url, headers, body):
			calls.append(url)
			return 200, "{}"

		hc.pair(hc.hadir_base(None, None), {"code": "HEP-TEST0000"}, transport=transport)
		hc.pair(hc.hadir_base(None, ""), {"code": "HEP-TEST0000"}, transport=transport)
		self.assertEqual(
			[urllib.parse.urlsplit(u).netloc for u in calls], ["app.hadir.chat", "app.hadir.chat"]
		)

	def test_the_configured_test_address_is_really_used(self):
		calls = []

		def transport(method, url, headers, body):
			calls.append(url)
			return 200, "{}"

		hc.pair(
			hc.hadir_base(None, "https://staging.hadir.test/"), {"code": "HEP-TEST0000"}, transport=transport
		)
		self.assertEqual(calls, ["https://staging.hadir.test/api/v1/hadir/erpnext/pair"])
		self.assertEqual(
			hc.hadir_base(None, "https://staging.hadir.test", "/api/v1/hadir"),
			"https://staging.hadir.test/api/v1/hadir",
		)
		with self.assertRaises(hc.HadirError):
			hc.hadir_base(None, "http://staging.hadir.test")

	def test_a_signed_answer_is_used_only_when_its_signature_is_valid(self):
		client = hc.PairedClient("https://staging.hadir.test", "hep_test", "hes_secret_for_tests")
		body = b'{"ttl":300,"widget":null}'
		good = "sha256=" + hmac.new(b"hes_secret_for_tests", body, hashlib.sha256).hexdigest()
		self.assertEqual(
			client.get_signed_answer(
				"/api/v1/hadir/erpnext/website_config", opener=lambda u, h, t: (200, body, good)
			)["ttl"],
			300,
		)
		for bad in ("", "sha256=" + "0" * 64):
			with self.assertRaises(hc.HadirError) as caught:
				client.get_signed_answer(
					"/api/v1/hadir/erpnext/website_config", opener=lambda u, h, t, b=bad: (200, body, b)
				)
			self.assertEqual(caught.exception.code, "answer_unsigned")

	def test_an_unreachable_hadir_is_a_hadir_error(self):
		with self.assertRaises(hc.HadirError) as caught:
			hc._send("POST", "https://127.0.0.1:9/never", {}, "", timeout=1)
		self.assertEqual(caught.exception.code, "unreachable")

	def test_no_custom_docperm_fixture(self):
		# a Custom DocPerm fixture replaces every standard role's permissions on that doctype.
		self.assertFalse((ROOT / "hadir_erpnext/fixtures/custom_docperm.json").exists())
		self.assertNotIn("Custom DocPerm", (ROOT / "hadir_erpnext/hooks.py").read_text())

	def test_actions_are_post_only_and_take_no_address(self):
		api = (ROOT / "hadir_erpnext/api.py").read_text()
		for name in ("pair", "unpair", "link_every_employee", "send_message"):
			head = api[: api.index(f"def {name}(")].rsplit("\n", 2)[-2]
			self.assertIn('methods=["POST"]', head, name)
		self.assertNotIn("engine_url", api[api.index("def pair(") : api.index("def unpair(")])
		self.assertIn('frappe.only_for(["Hadir Send WhatsApp"', api)


class RevokeTest(unittest.TestCase):
	def test_revoke_uses_frappes_password_store(self):
		# clearing the User column alone leaves the real secret valid.
		src = (ROOT / "hadir_erpnext/pairing.py").read_text()
		body = src[src.index("def _revoke(") : src.index("def _keys(")]
		self.assertIn('remove_encrypted_password("User", user, "api_secret")', body)
		self.assertNotIn('{"api_secret": None, "enabled": 0}', src)


if __name__ == "__main__":
	unittest.main()
