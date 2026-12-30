"""Network-free adapter, permissions, routing and isolated storage contracts."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
from multstudio import connections as c, rgb, routing
from multstudio import transport as t


def answer(text):
    return {"choices": [{"finish_reason": "stop", "message": {"content": text}}]}


class Connections(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.keys = {}
        self.secret = uuid.uuid4().hex
        for name, fn in [
            ("erase", self.keys.pop),
            ("get_key", self.keys.__getitem__),
            ("set_key", self.keys.__setitem__),
        ]:
            p = patch.object(c.vault, name, fn)
            p.start()
            self.addCleanup(p.stop)
        net = patch.object(t, "transfer")
        self.request = net.start()
        self.addCleanup(net.stop)

    def account(self, p="llama", model="model", enable=True):
        state = c.load(self.root)
        if enable:
            enabled = dict(state, loopback=True, cloud=True)
            c.persist(self.root, state, enabled)
            state = enabled
        item = c.entry(p, c.DRIVERS[p].url or "https://models.example.org/v1", model)
        state = c.save(self.root, state, item, self.secret)
        return state, state["items"][-1]

    def test_denied_by_default(self):
        for p in ("llama", "openai"):
            s, it = self.account(p, enable=False)
            with self.assertRaises(c.Refused):
                c.execute(self.root, s, it, "list", consent=True)
        self.request.assert_not_called()

    def test_one_consent_per_request(self):
        s, it = self.account()
        for op in ("list", "run", "probe"):
            with self.assertRaises(c.Refused):
                c.execute(self.root, s, it, op, task="script")
        self.request.assert_not_called()

    def test_task_specific_qualification(self):
        s, it = self.account()
        self.request.return_value = answer("Moon rises. Moon sets.")
        self.assertTrue(
            c.execute(self.root, s, it, "probe", task="script", consent=True)
        )
        s = c.mark(self.root, s, it, "script")
        s.update(default=it["id"])
        self.assertEqual(it["id"], c.selected(s, "script")["id"])
        self.assertIsNone(c.selected(s, "translate"))
        self.assertIsNone(c.selected(s, "video"))
        s["tasks"]["script"] = "builtin"
        self.assertIsNone(c.selected(s, "script"))

    def test_no_hidden_fallback(self):
        s, it = self.account("gemini")
        s = c.mark(self.root, s, it, "edit")
        s.update(default=it["id"], cloud=False)
        with self.assertRaises(c.Refused):
            c.selected(s, "edit")
        self.request.assert_not_called()

    def test_catalogue_and_auth(self):
        for name, d in c.DRIVERS.items():
            with self.subTest(driver=name):
                s, it = self.account(name)
                path, reply, expected = {
                    "comfy": (
                        "/models/checkpoints",
                        ["ok.safetensors", "unknown.pkl"],
                        "ok.safetensors",
                    ),
                    "ollama": (
                        "/api/tags",
                        dict(
                            models=[
                                dict(name="nice:8b"),
                                dict(name="foreign", remote_host="elsewhere"),
                            ]
                        ),
                        "nice:8b",
                    ),
                }.get(
                    name,
                    (
                        "/models",
                        dict(data=[dict(id="name"), dict(id="bad\npath")]),
                        "name",
                    ),
                )
                self.request.return_value = reply
                self.assertEqual(
                    [expected], c.execute(self.root, s, it, "list", consent=True)
                )
                ep, suffix, h, payload = self.request.call_args.args
                self.assertEqual((it["url"], path, None), (ep.url, suffix, payload))
                self.assertIn(self.secret, str(h))
                self.assertEqual("x-api-key" in h, d.wire == "messages")
        self.assertEqual(len(c.DRIVERS), self.request.call_count)

    def test_text_formats(self):
        for p, path, reply in [
            ("openai", "/chat/completions", answer("portrait")),
            (
                "anthropic",
                "/messages",
                {"content": [{"type": "text", "text": "portrait"}]},
            ),
            ("ollama", "/api/chat", {"message": {"content": "portrait"}, "done": True}),
        ]:
            s, it = self.account(p)
            self.request.return_value = reply
            self.assertTrue(
                c.execute(self.root, s, it, "probe", task="edit", consent=True)
            )
            self.assertEqual(self.request.call_args.args[1], path)
            self.assertNotIn(self.secret, str(self.request.call_args.args[3]))

    def test_no_tool_no_truncation(self):
        s, it = self.account()
        for resp in [
            answer("unknown-command"),
            answer("portrait\nremove"),
            answer(self.secret),
            answer("portrait"),
        ]:
            if resp == answer("portrait"):
                resp["choices"][0]["message"]["tool_calls"] = [{}]
            self.request.return_value = resp
            with self.assertRaises(c.Refused) as ex:
                c.execute(self.root, s, it, "probe", task="edit", consent=True)
            self.assertNotIn(self.secret, str(ex.exception))
        with self.assertRaises(c.Refused):
            c.single_text("messages", dict(stop_reason="max_tokens"))

    def test_refuse_probe_on_bad_content(self):
        s, it = self.account()
        for task, text in (
            ("analysis", "I cannot find 37."),
            ("script", "moon"),
            ("translate", "cat"),
        ):
            self.request.return_value = answer(text)
            with self.assertRaises(c.Refused):
                c.execute(self.root, s, it, "probe", task=task, consent=True)

    def test_refuse_stale_endpoint_and_key(self):
        s, it = self.account("custom")
        new = dict(it, url="https://elsewhere.example.org/v1")
        self.request.return_value = {"data": [dict(id="chat")]}
        c.execute(self.root, s, new, "list", consent=True)
        self.assertFalse(self.request.call_args.args[2])
        self.assertNotEqual(c._target(self.root, it), c._target(self.root, new))
        with self.assertRaises(c.Refused):
            c.execute(self.root, s, new, "probe", task="edit", consent=True)
        changed = c.save(self.root, s, new)
        self.assertFalse(self.keys)
        self.assertFalse(changed["items"][0]["key"])

    def test_credential_rotation_and_clear(self):
        s, it = self.account("openai")
        self.assertNotIn(
            self.secret, (self.root / "connections.json").read_text("utf8")
        )
        s = c.save(self.root, s, it, uuid.uuid4().hex)
        self.assertEqual(len(self.keys), 1)
        self.assertNotIn(self.secret, self.keys.values())
        s = c.save(self.root, s, s["items"][0], clear=True)
        self.assertFalse(self.keys)
        self.assertFalse(c.remove(self.root, s, it["id"])["items"])

    def test_snapshot_rollback(self):
        s, it = self.account()
        with patch.object(c, "persist", side_effect=OSError):
            with self.assertRaises(OSError):
                c.save(self.root, s, it, uuid.uuid4().hex)
        self.assertEqual([self.secret], list(self.keys.values()))
        self.assertEqual(s, c.load(self.root))

    def test_secret_does_not_enter_metadata(self):
        s, it = self.account()
        for field in ("model", "label"):
            with self.assertRaises(c.Refused):
                c.save(self.root, s, {**it, field: self.secret})
        self.assertNotIn(
            self.secret, (self.root / "connections.json").read_text("utf8")
        )

    def test_unknown_fields_refused(self):
        (self.root / "connections.json").write_text('{"debug": true}')
        with self.assertRaises(c.Refused):
            c.load(self.root)

    def test_unsupported_local_routes(self):
        s, it = self.account()
        for k in set(c.TASKS) - set(c.TEXT):
            with self.assertRaises(c.Refused):
                c.check(dict(s, tasks={k: it["id"]}))

    def test_native_selection(self):
        state = c.empty()
        state["tasks"]["video"] = "Video Ref"
        with self.assertRaises(c.Refused):
            c.native_config({}, state, "video")

    def test_denied_dialog(self):
        from types import SimpleNamespace

        s, it = self.account()
        s = c.mark(self.root, s, it, "analysis")
        c.persist(self.root, s, dict(s, default=it["id"]))
        e = SimpleNamespace(prefs=self.root / "settings.json", tr2=str, eng=True)
        with patch.object(routing, "confirm", return_value=False):
            self.assertIsNone(routing.request_text(e, None, "analysis", "Hello"))
        self.request.assert_not_called()


class Boundaries(unittest.TestCase):
    def test_addresses(self):
        for url in [
            "file:///file",
            "http://example.org",
            "https://u@invalid.example",
            "https://example.org?q=x",
            "https://example.org/%2f",
            "http://localhost:80",
            "https://127.0.0.1",
            "https://example.local",
            "http://192.168.10.2:3000",
            "https://example.test/a/../../token",
        ]:
            with self.assertRaises(c.Refused):
                c.endpoint(url)
        self.assertEqual("127.0.0.1", c.endpoint("http://localhost:8000/v1").host)

    def test_private_dns(self):
        with patch.object(
            t.socket,
            "getaddrinfo",
            return_value=[(0, 0, 0, 0, (ip, 443)) for ip in ("1.1.1.1", "127.0.0.1")],
        ):
            with self.assertRaises(c.Refused):
                t.address(c.endpoint("https://server.example"))

    def test_loopback_no_resolution(self):
        with patch.object(t.socket, "getaddrinfo", side_effect=AssertionError):
            self.assertEqual(
                t.address(c.endpoint("http://localhost:1234")), "127.0.0.1"
            )

    def test_malformed_rgb(self):
        ppm = b"P6\n1 1\n255\n\x11\x22\x33"
        self.assertEqual(rgb.read_frame(ppm).pixelColor(0, 0).name(), "#112233")
        for data in (
            ppm[:-1],
            ppm + b"!",
            ppm.replace(b"1 1", b"9999 9999"),
            b"PNG",
            b"",
        ):
            self.assertTrue(rgb.read_frame(data).isNull())
