import io
import json
import logging
import unittest

from app.logging_config import JsonFormatter


class LoggingTests(unittest.TestCase):
    def test_json_lines_and_whitelisted_fields(self):
        stream = io.StringIO()
        h = logging.StreamHandler(stream)
        h.setFormatter(JsonFormatter())
        log = logging.getLogger("test_json_logger")
        log.propagate = False
        log.addHandler(h)
        log.setLevel(logging.INFO)
        log.info("request", extra={"method": "GET", "route": "/", "status": 200, "password": "nope"})
        data = json.loads(stream.getvalue().strip())
        self.assertEqual(data["message"], "request")
        self.assertEqual(data["status"], 200)
        self.assertEqual(data["level"], "INFO")
        self.assertNotIn("password", data)
        self.assertNotIn("nope", stream.getvalue())

    def test_exception_message_and_traceback_are_not_logged(self):
        stream = io.StringIO()
        h = logging.StreamHandler(stream)
        h.setFormatter(JsonFormatter())
        log = logging.getLogger("test_exc_logger")
        log.propagate = False
        log.addHandler(h)
        try:
            raise ValueError("password=hunter2 host=db.internal")
        except ValueError:
            log.exception("boom")
        out = stream.getvalue()
        data = json.loads(out.strip())
        self.assertEqual(data["exception_type"], "ValueError")
        self.assertNotIn("hunter2", out)
        self.assertNotIn("Traceback", out)
        self.assertNotIn("db.internal", out)


if __name__ == "__main__":
    unittest.main()
