import httpx
import pytest

SOURCES = "/api/article-sources"
UNKNOWN = "/no-such-page"


def refusal(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}


UNEXPECTED_HOST = refusal("unexpected_host", "This app only answers requests to its own address.")
UNEXPECTED_ORIGIN = refusal(
    "unexpected_origin", "Other websites aren't allowed to change data in this app."
)


@pytest.mark.parametrize("host", ["localhost:8000", "127.0.0.1:8000"])
async def test_answers_requests_to_its_own_address(client: httpx.AsyncClient, host: str) -> None:
    response = await client.get(SOURCES, headers={"Host": host})

    assert response.status_code == 200


@pytest.mark.parametrize("path", [SOURCES, UNKNOWN])
@pytest.mark.parametrize(
    "host",
    [
        "evil.example",
        "evil.example:8000",
        "localhost.evil.example:8000",
        "localhost",
        "localhost:9999",
        "127.0.0.1:9999",
        "",
    ],
)
async def test_refuses_an_unexpected_host(client: httpx.AsyncClient, host: str, path: str) -> None:
    response = await client.get(path, headers={"Host": host})

    assert response.status_code == 403
    assert response.json() == UNEXPECTED_HOST


@pytest.mark.parametrize("path", [SOURCES, UNKNOWN])
async def test_refuses_a_missing_host(client: httpx.AsyncClient, path: str) -> None:
    request = client.build_request("GET", path)
    del request.headers["Host"]

    response = await client.send(request)

    assert response.status_code == 403
    assert response.json() == UNEXPECTED_HOST


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
@pytest.mark.parametrize(
    "origin",
    ["https://evil.example", "http://localhost:9999", "https://localhost:8000", "null", ""],
)
async def test_refuses_a_change_from_an_unexpected_origin(
    client: httpx.AsyncClient, method: str, origin: str
) -> None:
    response = await client.request(method, UNKNOWN, headers={"Origin": origin})

    assert response.status_code == 403
    assert response.json() == UNEXPECTED_ORIGIN


async def test_lets_a_change_without_an_origin_through(client: httpx.AsyncClient) -> None:
    response = await client.post(UNKNOWN)

    assert response.status_code == 404


@pytest.mark.parametrize("origin", ["http://localhost:8000", "http://127.0.0.1:8000"])
async def test_lets_a_change_from_its_own_pages_through(
    client: httpx.AsyncClient, origin: str
) -> None:
    response = await client.post(UNKNOWN, headers={"Origin": origin})

    assert response.status_code == 404


async def test_lets_a_read_from_any_origin_through(client: httpx.AsyncClient) -> None:
    response = await client.get(SOURCES, headers={"Origin": "https://evil.example"})

    assert response.status_code == 200
