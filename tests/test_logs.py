"""Тесты декодера логов log4j."""
import unittest

from m3mc.service import LogDecoder, parse_log_xml

EVENT = """<log4j:Event logger="fuu" timestamp="1" level="INFO" thread="Render thread">
    <log4j:Message><![CDATA[Created: 256x256x0 atlas]]></log4j:Message>
  </log4j:Event>"""


class TestLogDecoder(unittest.TestCase):
    def test_multi_line_event(self):
        decoder = LogDecoder()
        out = []
        for line in EVENT.splitlines():
            out.extend(decoder.feed(line))
        self.assertEqual(out, ["Created: 256x256x0 atlas"])

    def test_warn_prefixed(self):
        warn = """<log4j:Event logger="x" timestamp="1" level="WARN" thread="main">
    <log4j:Message><![CDATA[Something odd]]></log4j:Message>
  </log4j:Event>"""
        self.assertEqual(parse_log_xml(warn), ["[WARN] [main] Something odd"])

    def test_plain_lines_pass_through(self):
        decoder = LogDecoder()
        self.assertEqual(decoder.feed("Minecraft launch"), ["Minecraft launch"])
        self.assertEqual(decoder.feed(""), [])

    def test_throwable_lines(self):
        event = """<log4j:Event logger="x" timestamp="1" level="ERROR" thread="main">
    <log4j:Message><![CDATA[boom]]></log4j:Message>
    <log4j:Throwable><![CDATA[java.lang.NullPointerException
	at a.b(C.java:1)]]></log4j:Throwable>
  </log4j:Event>"""
        out = parse_log_xml(event)
        self.assertEqual(out[0], "[ERROR] [main] boom")
        self.assertIn("java.lang.NullPointerException", out[1])

    def test_two_events_in_one_chunk(self):
        chunk = EVENT + "\n" + EVENT
        self.assertEqual(len(parse_log_xml(chunk)), 2)

    def test_incomplete_event_buffered(self):
        decoder = LogDecoder()
        lines = EVENT.splitlines()
        self.assertEqual(decoder.feed(lines[0]), [])
        self.assertEqual(decoder.feed(lines[1]), [])
        self.assertEqual(decoder.feed(lines[2]), ["Created: 256x256x0 atlas"])


if __name__ == "__main__":
    unittest.main()
