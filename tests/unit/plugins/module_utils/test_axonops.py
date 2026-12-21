"""do_request must describe a failure without showing a credential."""
import json
import socket

import pytest

from ansible_collections.axonops.axonops.plugins.module_utils.axonops import AxonOps

AUTH_TOKEN = "cloud-token-5f1c"
API_TOKEN = "self-hosted-token-77ab"
PASSWORD = "pass/word+\"91"
JWT = "login-token-e02d"
SECRET_DATA = "integration-secret-3c9e"
SECRETS = (AUTH_TOKEN, API_TOKEN, PASSWORD, JWT, SECRET_DATA)

PATH = "/api/v1/thing"


def client(api, kind):
    if kind == "auth_token":
        return AxonOps("org", base_url=api.url, auth_token=AUTH_TOKEN)
    if kind == "api_token":
        return AxonOps("org", base_url=api.url, api_token=API_TOKEN)
    api.responses["/api/login"] = (200, {"token": JWT})
    return AxonOps("org", base_url=api.url, username="alice", password=PASSWORD)


def assert_no_secret(text):
    for secret in SECRETS:
        assert secret not in text
        assert json.dumps(secret)[1:-1] not in text


@pytest.mark.parametrize("kind", ["auth_token", "api_token", "login"])
@pytest.mark.parametrize("status", [400, 401, 403, 500])
def test_http_error_hides_credentials(api, kind, status):
    api.responses[PATH] = (status, "reason from the server")
    result, error = client(api, kind).do_request(PATH, method="POST", json_data={"key": SECRET_DATA})
    assert result is None
    assert_no_secret(error)
    assert "Authorization" not in error
    for part in ("POST", api.url + PATH, str(status), "reason from the server"):
        assert part in error


def test_connection_error_hides_credentials():
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{unused.getsockname()[1]}"
    _, error = AxonOps("org", base_url=url, auth_token=AUTH_TOKEN).do_request(
        PATH, method="POST", json_data={"key": SECRET_DATA})
    assert_no_secret(error)
    assert "Authorization" not in error
    assert "POST" in error and url + PATH in error
    assert "refused" in error


def test_unexpected_status_hides_headers(api):
    api.responses[PATH] = (202, "accepted")
    _, error = client(api, "auth_token").do_request(PATH)
    assert "202" in error and "accepted" in error
    assert "response-header-value" not in error


@pytest.mark.parametrize("status", [401, 403])
@pytest.mark.parametrize("kind, named, not_named", [
    ("auth_token", ("auth_token", "AXONOPS_TOKEN"), ("api_token", "AXONOPS_PASSWORD")),
    ("api_token", ("api_token", "AXONOPS_API_TOKEN"), ("auth_token", "AXONOPS_PASSWORD")),
    ("login", ("username", "password", "AXONOPS_USERNAME", "AXONOPS_PASSWORD"), ("auth_token", "api_token")),
])
def test_rejected_credential_names_its_source(api, status, kind, named, not_named):
    api.responses[PATH] = (status, "")
    _, error = client(api, kind).do_request(PATH)
    for name in named:
        assert name in error
    for name in not_named:
        assert name not in error


def test_rejected_request_without_credential_says_none_was_set(api):
    api.responses[PATH] = (401, "")
    _, error = AxonOps("org", base_url=api.url).do_request(PATH)
    assert "AXONOPS_TOKEN" in error and "AXONOPS_API_TOKEN" in error
    assert "no credential" in error.lower()


def test_other_errors_do_not_blame_the_credential(api):
    api.responses[PATH] = (500, "boom")
    _, error = client(api, "auth_token").do_request(PATH)
    assert "AXONOPS_TOKEN" not in error


def test_rejected_login_hides_password(api):
    api.responses["/api/login"] = (401, "wrong user or password")
    errors = " ".join(AxonOps("org", base_url=api.url, username="alice", password=PASSWORD).errors)
    assert_no_secret(errors)
    assert "AXONOPS_PASSWORD" in errors


def test_rejected_login_does_not_blame_the_api_token(api):
    api.responses["/api/login"] = (401, "wrong user or password")
    errors = " ".join(AxonOps(
        "org", base_url=api.url, username="alice", password=PASSWORD, api_token=API_TOKEN).errors)
    assert "AXONOPS_PASSWORD" in errors
    assert "AXONOPS_API_TOKEN" not in errors


def test_token_with_newline_is_not_printed(api):
    _, error = AxonOps("org", base_url=api.url, auth_token=AUTH_TOKEN + "\n").do_request(PATH)
    assert error
    assert_no_secret(error)


def test_credentials_repeated_by_the_server_are_masked(api):
    api.responses[PATH] = (400, lambda request: "bad request: " + request["headers"]["Authorization"])
    _, error = client(api, "login").do_request(PATH)
    assert "bad request" in error
    assert_no_secret(error)


@pytest.mark.parametrize("url_password", ["url-password", "a%2furl-password", "a!b%40url-password"])
def test_password_in_base_url_is_masked(api, url_password):
    url = api.url.replace("http://", f"http://proxyuser:{url_password}@")
    api.responses[PATH] = (500, "")
    _, error = AxonOps("org", base_url=url).do_request(PATH)
    assert "url-password" not in error
    assert PATH in error


def test_invalid_base_url_returns_an_error():
    _, error = AxonOps("org", base_url="http://[::1", auth_token=AUTH_TOKEN).do_request(PATH)
    assert error.startswith("GET http://[::1" + PATH)


@pytest.mark.parametrize("ensure_ascii", [True, False])
@pytest.mark.parametrize("escape", [
    lambda body: body,
    lambda body: body.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e"),
])
def test_secrets_repeated_in_escaped_json_are_masked(api, escape, ensure_ascii):
    secret = 'Pä <3 "Axon\\Ops" & more>'
    api.responses[PATH] = (400, lambda request: "bad request: " + escape(
        json.dumps(json.loads(request["body"]), ensure_ascii=ensure_ascii)))
    _, error = AxonOps("org", base_url=api.url, auth_token=AUTH_TOKEN, secrets=[secret]).do_request(
        PATH, method="POST", json_data={"key": secret})
    assert error.endswith('bad request: {"key": "********"}')


def test_successful_request_returns_the_answer(api):
    api.responses[PATH] = (200, {"a": 1})
    assert client(api, "auth_token").do_request(PATH) == ({"a": 1}, None)
    assert api.requests[-1]["headers"]["Authorization"] == f"Bearer {AUTH_TOKEN}"
