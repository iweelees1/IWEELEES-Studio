"""No network, installed models or user files are used."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import studio_logic as core


class NovaTests(unittest.TestCase):
    def test_tags_filter_and_deduplicate(self):
        tags = {"models": [{"name": n} for n in
            ["qwen3:8b", "skip:cloud", "bad-cloud:9b", "qwen3:8b", "https://example.com", "../model", ""]]
            + [{"name": "alias", "remote_host": "example.org"}, {"name": "other", "remote_model": "vendor"}]}
        self.assertEqual(core.local_models(tags), ["qwen3:8b"])
        self.assertEqual(core.local_models({"models": []}), [])
        with self.assertRaises(ValueError):
            core.local_models({})

    def test_recheck_before_chat(self):
        core.verify_model({"details": {"format": "gguf"}, "capabilities": ["completion"]})
        for info in ({}, {"remote_model": "foo", "model_info": {"size": 20}},
                     {"model_info": {"type": "bert"}, "capabilities": ["embedding"]}):
            with self.assertRaises(ValueError):
                core.verify_model(info)

    def test_unicode_across_tcp_reads(self):
        stream = core.Stream("chat")
        data = b"\r\n".join(json.dumps(item, ensure_ascii=False).encode() for item in
                           ({"message": {"thinking": "internal"}}, {"message": {"content": "При"}},
                            {"message": {"content": "вет!"}}, {"done": True}))
        answer = []
        for byte in data:
            answer += stream.read(bytes([byte]))
        answer += stream.read(b"", final=True)
        self.assertEqual("".join(answer), "Привет!")

    def test_pull(self):
        stream = core.Stream("pull")
        self.assertEqual(stream.read(b'{"total":20,"completed":5}\n{"total":9,"completed":10}\r\n'), [25,100])
        stream.read(b'{"status":"success"}', final=True)
        self.assertTrue(stream.done)

    def test_broken_streams(self):
        for raw in (b'{"error":"missing"}', b'{}', b'{"done":', b'{"done":true}\n{}',
                    b'{"remote_host":"somewhere"}', b'{"message":{"content":[]}}', b'\xff'):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    core.Stream("chat").read(raw, final=True)
        with self.assertRaises(ValueError):
            core.Stream("pull").read(b'{"status":"downloading"}', final=True)

    def test_bounded_context_is_explicit(self):
        history = [(str(i), "reply") for i in range(8)]
        plain = core.chat_body(core.MODEL, "припев")
        self.assertEqual(len(plain["messages"]), 2)
        self.assertEqual(plain["messages"][-1]["content"], "припев")
        data = core.chat_body(core.MODEL, "вопрос", history, ("трек", "жанр", 123, "C", "мои строки"))
        self.assertIn("мои строки", data["messages"][-1]["content"])
        self.assertEqual(data["messages"][1]["content"], "4")
        self.assertFalse(data["think"])
        with self.assertRaises(ValueError):
            core.chat_body("model:cloud", "hi")
        with self.assertRaises(ValueError):
            core.chat_body("qwen3:8b", " ")

    def test_project_memory(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("CREATE TABLE track(id INTEGER PRIMARY KEY, title TEXT)")
        db.execute("INSERT INTO track VALUES(1,'A'),(2,'B')")
        m = core.ProjectMemory(db)
        m.append(None, "a", "b")
        m.append(1, "s", "")
        self.assertEqual(m.history(1), [])
        for n in range(22):
            m.append(1, str(n), "ans")
        m.append(2, "другой трек", "припев")
        self.assertEqual(len(m.history(1)), 20)
        self.assertEqual(m.history(1)[0], ("2","ans"))
        m.clear(1)
        self.assertEqual(m.history(1), [])
        self.assertEqual(core.ProjectMemory(db).history(2), [("другой трек", "припев")])

    def test_lyrics(self):
        report = core.lyric_report("[Припев]\nМоя весна!\n\nмоя весна\nЁж.")
        self.assertIn("Строк — 3", report)
        self.assertIn("Слов — 5", report)
        self.assertIn("от 1 до 4", report)
        self.assertIn("×2", report)
        with self.assertRaises(ValueError):
            core.lyric_report("  \n[Бридж]")


class ExportTests(unittest.TestCase):
    def test_select_siblings_and_exports(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            flp = base / "Трек.flp"
            flp.touch()
            for name in ["Exports/трек_v2.WAV", "Трек.mp3", "Трекер.mp3", "Демо.flac",
                         "Backup/Трек.wav", "Exports/x/y.mp3", "Трек.mp4", "test.txt"]:
                target = base / name
                target.parent.mkdir(exist_ok=True, parents=True)
                target.write_bytes(b"demo")
            (base/"Zero.wav").touch()
            rows = core.exports(flp, [str(base/"Трек.mp3")])
            self.assertEqual(len(rows), 3)
            self.assertEqual(Path(rows[0][2]).name, "трек_v2.WAV")
            self.assertEqual([row[0] for row in rows], [True, False, False])
            self.assertEqual(len(core.exports(flp, [], base/"Exports")), 1)
            self.assertEqual((base/"Трек.mp3").read_bytes(), b"demo")
            with self.assertRaises(ValueError):
                core.exports(base/"Missing.flp", [])

    def test_analysis_is_read_only(self):
        args = core.meter_args("песня.WAV")
        self.assertEqual(args[-2:], ["null", "-"])
        self.assertIn("file", args)
        self.assertEqual(args[args.index("-i")+1], "песня.WAV")
        log = 'other {data}\n{\n "input_i": "-14.50", "input_lra": "2", "input_tp": "0.04"\n}\n'
        self.assertEqual(core.meter_values(log), (-14.5, 0.04, 2))
        for bad in ("", log.replace("0.04", "-inf"), "{bad}"):
            with self.assertRaises(ValueError):
                core.meter_values(bad)


if __name__ == "__main__":
    unittest.main()
