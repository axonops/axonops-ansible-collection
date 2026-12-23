"""Shared fixtures: the collection on the import path, and a stub AxonOps API."""
import http.server
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]


def _collections_root():
    """Return a folder that holds ansible_collections/axonops/axonops."""
    if REPO.parts[-3:] == ("ansible_collections", "axonops", "axonops"):
        return REPO.parents[2]
    root = pathlib.Path(tempfile.mkdtemp(prefix="axonops-collection-"))
    link = root / "ansible_collections" / "axonops" / "axonops"
    link.parent.mkdir(parents=True)
    link.symlink_to(REPO)
    return root


COLLECTIONS_ROOT = _collections_root()
sys.path.insert(0, str(COLLECTIONS_ROOT))


class StubApi:
    """HTTP server that gives the answer set for a path, or 404.

    An answer is (status, body) or (status, body, extra headers).
    """

    def __init__(self):
        self.responses = {}
        self.requests = []
        stub = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _answer(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length).decode()
                stub.requests.append({
                    "method": self.command, "path": self.path, "headers": dict(self.headers), "body": body})
                entry = stub.responses.get(
                    (self.command, self.path), stub.responses.get(self.path, (404, "not found")))
                status, answer = entry[:2]
                extra = entry[2] if len(entry) > 2 else {}
                if callable(answer):
                    answer = answer(stub.requests[-1])
                if not isinstance(answer, str):
                    answer = json.dumps(answer)
                self.send_response(status)
                self.send_header("X-Stub", "response-header-value")
                for name, value in extra.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(answer.encode())))
                self.end_headers()
                self.wfile.write(answer.encode())

            do_GET = do_POST = do_DELETE = do_PUT = _answer

            def log_message(self, *args):
                pass

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def api():
    stub = StubApi()
    yield stub
    stub.close()


@pytest.fixture
def run_playbook(tmp_path):
    """Run tasks on localhost with -vvv and return the exit code and everything that Ansible prints."""

    def run(tasks, variables, env=None):
        # The variables come from a separate file, so Ansible cannot show them as part of a task's source.
        (tmp_path / "variables.json").write_text(json.dumps(variables))
        (tmp_path / "play.yml").write_text(json.dumps([{
            "hosts": "localhost",
            "gather_facts": False,
            "vars": {"ansible_python_interpreter": sys.executable},
            "tasks": tasks,
        }]))
        result = subprocess.run(
            [str(pathlib.Path(sys.executable).parent / "ansible-playbook"), "-vvv", "--diff",
             "-e", "@variables.json", "play.yml"],
            capture_output=True, text=True, check=False, timeout=300, cwd=tmp_path,
            env={
                **{k: v for k, v in os.environ.items() if not k.startswith("AXONOPS_")},
                "ANSIBLE_COLLECTIONS_PATH": str(COLLECTIONS_ROOT),
                "ANSIBLE_LOCALHOST_WARNING": "false",
                "ANSIBLE_LOCAL_TEMP": str(tmp_path / "local"),
                "ANSIBLE_REMOTE_TEMP": str(tmp_path / "remote"),
                "ANSIBLE_NOCOLOR": "1",
                "no_proxy": "127.0.0.1",
                **(env or {}),
            })
        return result.returncode, result.stdout + result.stderr

    return run


@pytest.fixture
def run_module(run_playbook):
    """Run one module through Ansible, as a user does."""

    def run(name, args, env=None):
        return run_playbook(
            [{f"axonops.axonops.{name}": "{{ module_arguments }}"}], {"module_arguments": args}, env)

    return run
