import http.server
import io
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "bin", "cmt")

_loader = importlib.machinery.SourceFileLoader("cmt", BIN)
_spec = importlib.util.spec_from_loader("cmt", _loader)
cmt = importlib.util.module_from_spec(_spec)
_loader.exec_module(cmt)


class ParseVariants(unittest.TestCase):
    def test_strips_numbering_bullets_and_quotes(self):
        text = "1. feat: add a\n- `fix: b`\n\"docs: it's c\"\n* chore: d\n2) test: e"
        self.assertEqual(cmt.parse_variants(text, 9),
                         ["feat: add a", "fix: b", "docs: it's c", "chore: d", "test: e"])

    def test_drops_reasoning(self):
        self.assertEqual(cmt.parse_variants("<think>a\nb</think>\nfeat: x", 3), ["feat: x"])
        self.assertEqual(cmt.parse_variants("a\nb</think>\nfeat: x", 3), ["feat: x"])

    def test_limit_duplicates_and_fences(self):
        text = "```\nfeat: x\nfeat: x\nfix: y\nfix: z\n```"
        self.assertEqual(cmt.parse_variants(text, 2), ["feat: x", "fix: y"])

    def test_empty(self):
        self.assertEqual(cmt.parse_variants("<think>only</think>\n\n", 3), [])

    def test_drops_a_chatty_preamble(self):
        text = "Here are three commit messages:\n\nfeat: x\nfix: y"
        self.assertEqual(cmt.parse_variants(text, 3), ["feat: x", "fix: y"])


class Config(unittest.TestCase):
    def test_defaults(self):
        cfg = cmt.load_config("/nonexistent/config.json", environ={})
        self.assertEqual(cfg["provider"], "ollama")
        self.assertIn("openai", cfg["providers"])

    def test_file_and_env(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.json")
            with open(path, "w") as f:
                json.dump({"provider": "mine", "lang": "Russian", "exclude": ["*.snap"],
                           "providers": {"mine": {"base_url": "http://x/v1", "model": "m"},
                                         "openai": {"model": "other"}}}, f)
            cfg = cmt.load_config(path, environ={})
            self.assertEqual((cfg["provider"], cfg["lang"]), ("mine", "Russian"))
            self.assertEqual(cfg["providers"]["openai"]["model"], "other")
            self.assertTrue(cfg["providers"]["openai"]["base_url"].startswith("https://"))
            self.assertIn("*.snap", cfg["exclude"])
            self.assertIn(".env", cfg["exclude"])
            cfg = cmt.load_config(path, environ={"CMT_PROVIDER": "ollama", "CMT_LANG": "German"})
            self.assertEqual((cfg["provider"], cfg["lang"]), ("ollama", "German"))

    def test_bad_json(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.json")
            with open(path, "w") as f:
                f.write("{nope")
            with self.assertRaises(cmt.CmtError):
                cmt.load_config(path, environ={})


class SpinnerTest(unittest.TestCase):
    class Tty(io.StringIO):
        def isatty(self):
            return True

    def test_silent_when_not_a_terminal(self):
        out = io.StringIO()
        with cmt.Spinner("waiting", stream=out):
            time.sleep(0.25)
        self.assertEqual(out.getvalue(), "")

    def test_draws_and_erases_in_a_terminal(self):
        out = self.Tty()
        with cmt.Spinner("waiting", stream=out):
            time.sleep(0.25)
        self.assertIn("waiting 0s", out.getvalue())
        self.assertTrue(out.getvalue().endswith("\r\033[K"))

    def test_can_be_disabled(self):
        out = self.Tty()
        with cmt.Spinner("waiting", stream=out, enabled=False):
            time.sleep(0.15)
        self.assertEqual(out.getvalue(), "")


class FakeLLM(http.server.BaseHTTPRequestHandler):
    seen = []
    answer = "feat: add greeting\nfix: handle empty name\ndocs: update readme"
    status = 200

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeLLM.seen.append({"path": self.path, "auth": self.headers.get("Authorization"),
                             "body": body})
        data = json.dumps({"choices": [{"message": {"content": FakeLLM.answer}}]}).encode()
        self.send_response(FakeLLM.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), FakeLLM)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeLLM.seen = []
        FakeLLM.status = 200
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "repo")
        conf = os.path.join(self.tmp.name, "conf", "cmt")
        os.makedirs(self.repo)
        os.makedirs(conf)
        port = self.server.server_address[1]
        with open(os.path.join(conf, "config.json"), "w") as f:
            json.dump({"provider": "fake", "providers": {"fake": {
                "base_url": "http://127.0.0.1:%d/v1" % port, "model": "m",
                "api_key_env": "FAKE_KEY"}}}, f)
        self.env = dict(os.environ, XDG_CONFIG_HOME=os.path.join(self.tmp.name, "conf"),
                        FAKE_KEY="sekret", GIT_EDITOR="true", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        self.env.pop("CMT_PROVIDER", None)
        self.env.pop("CMT_LANG", None)
        self.git("init", "-q")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True,
                              capture_output=True, text=True).stdout

    def write(self, name, text):
        with open(os.path.join(self.repo, name), "w") as f:
            f.write(text)

    def cmt(self, *args, stdin=None):
        return subprocess.run([BIN, *args], cwd=self.repo, env=self.env, input=stdin,
                              capture_output=True, text=True)

    def test_nothing_staged(self):
        r = self.cmt()
        self.assertEqual(r.returncode, 2)
        self.assertIn("no staged changes", r.stderr)
        self.assertEqual(FakeLLM.seen, [])

    def test_prints_variants_in_fresh_repo(self):
        self.write("a.txt", "hello\n")
        self.git("add", "a.txt")
        r = self.cmt("-n", "2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines(), ["feat: add greeting", "fix: handle empty name"])
        self.assertEqual(r.stderr, "")  # no spinner when output is captured
        req = FakeLLM.seen[0]
        self.assertEqual(req["path"], "/v1/chat/completions")
        self.assertEqual(req["auth"], "Bearer sekret")
        self.assertIn("a.txt", req["body"]["messages"][1]["content"])

    def test_secrets_and_lockfiles_are_not_sent(self):
        os.makedirs(os.path.join(self.repo, "sub"))
        self.write("a.txt", "hello\n")
        self.write(".env", "TOKEN=topsecret\n")
        self.write("sub/.env.local", "TOKEN=alsosecret\n")
        self.write("package-lock.json", '{"lock": "noise"}\n')
        self.git("add", "-A")
        self.assertEqual(self.cmt().returncode, 0)
        sent = FakeLLM.seen[0]["body"]["messages"][1]["content"]
        self.assertIn("+hello", sent)
        self.assertNotIn("topsecret", sent)
        self.assertNotIn("alsosecret", sent)
        self.assertNotIn("noise", sent)

    def test_commit_flow(self):
        self.write("a.txt", "hello\n")
        self.git("add", "a.txt")
        r = self.cmt("-c", stdin="2\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.git("log", "-1", "--pretty=%s").strip(), "fix: handle empty name")

    def test_commit_cancel(self):
        self.write("a.txt", "hello\n")
        self.git("add", "a.txt")
        self.assertEqual(self.cmt("-c", stdin="q\n").returncode, 0)
        self.assertEqual(self.git("status", "--short").strip(), "A  a.txt")

    def test_server_error(self):
        FakeLLM.status = 500
        self.write("a.txt", "hello\n")
        self.git("add", "a.txt")
        r = self.cmt()
        self.assertEqual(r.returncode, 1)
        self.assertIn("HTTP 500", r.stderr)

    def agent(self, body):
        """A stand-in for a command-line agent such as `claude -p`."""
        path = os.path.join(self.tmp.name, "agent.py")
        with open(path, "w") as f:
            f.write("import sys\n" + body)
        return [sys.executable, path]

    def use(self, provider):
        path = os.path.join(self.env["XDG_CONFIG_HOME"], "cmt", "config.json")
        with open(path, "w") as f:
            json.dump({"provider": "agent", "providers": {"agent": provider}}, f)

    def stage(self):
        self.write("a.txt", "hello\n")
        self.git("add", "a.txt")

    def test_command_provider_gets_the_prompt_on_stdin(self):
        seen = os.path.join(self.tmp.name, "seen.txt")
        self.use({"type": "command", "command": self.agent(
            "open(%r, 'w').write(sys.stdin.read())\nprint('Here you go:\\nfeat: from agent\\nfix: also agent')" % seen)})
        self.stage()
        r = self.cmt()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines(), ["feat: from agent", "fix: also agent"])
        with open(seen) as f:
            prompt = f.read()
        self.assertIn("You write git commit messages", prompt)
        self.assertIn("+hello", prompt)
        self.assertEqual(FakeLLM.seen, [])

    def test_command_provider_can_take_the_prompt_as_an_argument(self):
        self.use({"type": "command", "input": "arg", "command": self.agent(
            "assert sys.stdin.read() == ''\nprint('feat: arg ' + str('+hello' in sys.argv[-1]))")})
        self.stage()
        r = self.cmt()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "feat: arg True")

    def test_command_provider_errors(self):
        self.stage()
        self.use({"type": "command", "command": ["cmt-no-such-program"]})
        r = self.cmt()
        self.assertEqual(r.returncode, 1)
        self.assertIn("command not found: cmt-no-such-program", r.stderr)
        self.use({"type": "command", "command": self.agent("sys.stderr.write('not signed in'); sys.exit(3)")})
        r = self.cmt()
        self.assertEqual(r.returncode, 1)
        self.assertIn("exited with code 3: not signed in", r.stderr)
        self.use({"type": "command", "command": "claude -p"})
        self.assertIn('needs "command"', self.cmt().stderr)
        self.use({"type": "magic"})
        self.assertIn("unknown provider type", self.cmt().stderr)

    def test_unknown_provider(self):
        r = self.cmt("-p", "nope")
        self.assertEqual(r.returncode, 1)
        self.assertIn("unknown provider", r.stderr)


if __name__ == "__main__":
    unittest.main()