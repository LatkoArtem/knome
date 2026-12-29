"""The browser demo: the same FastAPI app, called without a network.

Replaced here, because these packages are not built for the browser:
  kuzu       the same database, version 0.11.3, compiled to WebAssembly
  langgraph  the two graphs of the app only choose one step, so a small class runs them
  slowapi, apscheduler, langchain  empty: one visitor needs no rate limit, the tab does not live until the next
             morning, and there is no language model, so the answers come from the rules of the agents
  the search of a food in Open Food Facts is off: nothing that a visitor writes leaves the tab
"""
import asyncio
import json
import sys
from types import ModuleType, SimpleNamespace

import anyio.to_thread
import browser


def _module(name: str, **content) -> None:
    parts = name.split(".")
    for end in range(1, len(parts) + 1):
        sys.modules.setdefault(".".join(parts[:end]), ModuleType(parts[end - 1]))
    vars(sys.modules[name]).update(content)


class Result:
    def __init__(self, rows: list):
        self.rows, self.next = rows, 0

    def has_next(self) -> bool:
        return self.next < len(self.rows)

    def get_next(self) -> list:
        self.next += 1
        return self.rows[self.next - 1]


class Database:
    def __init__(self, _path: str):
        pass


class Connection:
    def __init__(self, _database: Database):
        pass

    def execute(self, query: str, params: dict | None = None) -> Result:
        return Result(json.loads(browser.query(query, json.dumps(params or {}))))


class StateGraph:
    def __init__(self, _state=None):
        self.nodes, self.edges = {}, {}

    def add_node(self, name, func):
        self.nodes[name] = func

    def add_edge(self, start, end):
        self.edges[start] = lambda state: end

    def add_conditional_edges(self, start, route, names=None):
        self.edges[start] = lambda state: (names or {}).get(route(state), route(state))

    def compile(self):
        return self

    async def ainvoke(self, state: dict) -> dict:
        step = self.edges["start"](state)
        while step != "end":
            change = self.nodes[step](state)
            state = {**state, **((await change if asyncio.iscoroutine(change) else change) or {})}
            step = self.edges[step](state)
        return state


async def _here(func, *args, **_):  # there are no threads in the browser, so a function runs in place
    return func(*args)


class Limiter:
    def __init__(self, **_):
        pass

    def limit(self, _rule):
        return lambda func: func


_module("kuzu", Database=Database, Connection=Connection)
_module("langgraph.graph", StateGraph=StateGraph, START="start", END="end")
_module("langchain_core.messages", HumanMessage=None, SystemMessage=None)
_module("langchain_ollama", ChatOllama=type("ChatOllama", (), {}))
_module("apscheduler.schedulers.asyncio", AsyncIOScheduler=type("AsyncIOScheduler", (), {}))
_module("slowapi.errors", RateLimitExceeded=type("RateLimitExceeded", (Exception,), {}))
_module("slowapi.util", get_remote_address=None)
_module("slowapi", Limiter=Limiter, _rate_limit_exceeded_handler=None)
anyio.to_thread.run_sync = _here

import httpx  # noqa: E402

import integrations.food  # noqa: E402
import llm.client  # noqa: E402
from graph.schema import init_schema  # noqa: E402
from main import app  # noqa: E402

llm.client._checked = (float("inf"), False)  # do not look for Ollama on the computer of the visitor
integrations.food._search_off = lambda _query: _here(lambda: None)
init_schema()

_http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://browser")  # keeps the cookies
_sockets: dict[int, SimpleNamespace] = {}


async def call(method: str, path: str, headers: str, body: str) -> tuple[int, str, bytes]:
    reply = await _http.request(method, path, content=body, headers=json.loads(headers))
    return reply.status_code, reply.headers.get("content-type", ""), reply.content


def socket(id: int, path: str, text: str | None) -> None:
    """The first call opens a WebSocket, the next ones bring a message, and None closes it."""
    if id in _sockets:
        event = {"type": "websocket.receive", "text": text} if text is not None else {"type": "websocket.disconnect", "code": 1000}
        _sockets[id].inbox.put_nowait(event)
        return
    inbox = asyncio.Queue()
    inbox.put_nowait({"type": "websocket.connect"})

    async def send(message: dict) -> None:
        browser.send(id, json.dumps(message))
        await asyncio.sleep(0)

    async def run() -> None:
        scope = {"type": "websocket", "path": path, "raw_path": path.encode(), "root_path": "", "scheme": "ws", "query_string": b"",
                 "headers": [], "subprotocols": [], "client": ("browser", 0), "server": ("browser", 80), "asgi": {"version": "3.0"}}
        try:
            await app(scope, inbox.get, send)
        finally:
            _sockets.pop(id, None)

    _sockets[id] = SimpleNamespace(inbox=inbox, task=asyncio.ensure_future(run()))
