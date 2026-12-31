"""The demo page runs this server in the browser through frontend/src/browser/bridge.py.

Here the bridge starts in a separate process, with the usual Kuzu in place of the one for WebAssembly."""
import os
import subprocess
import sys
from pathlib import Path

BRIDGE = Path(__file__).parents[2] / "frontend/src/browser"
SCRIPT = """
import asyncio, json, sys, types
import kuzu

real = kuzu.Connection(kuzu.Database(":memory:"))
sent = []

def query(text, params):
    result, rows = real.execute(text, json.loads(params)), []
    while result.has_next():
        rows.append(result.get_next())
    return json.dumps(rows)

sys.modules["browser"] = types.SimpleNamespace(query=query, send=lambda id, message: sent.append(json.loads(message)))
import bridge

async def main():
    async def ask(method, path, token=""):
        headers = {"Accept-Language": "en", "Authorization": f"Bearer {token}"}
        status, _, content = await bridge.call(method, path, json.dumps(headers), "")
        return status, json.loads(content)

    status, guest = await ask("POST", "/api/auth/demo")
    assert status == 200, guest
    records = f"/api/records/{guest['user_id']}"
    before = len((await ask("GET", records, guest["token"]))[1]["records"]["Transaction"])
    bridge.socket(1, f"/ws/chat/{guest['user_id']}", None)
    bridge.socket(1, "", json.dumps({"auth": guest["token"], "lang": "en"}))
    bridge.socket(1, "", json.dumps({"text": "spent 250 on groceries"}))
    for _ in range(200):
        await asyncio.sleep(0.05)
        texts = [json.loads(m["text"]) for m in sent if m["type"] == "websocket.send"]
        if {"done": True} in texts:
            break
    assert "".join(t.get("token", "") for t in texts) == "Saved: 250 UAH, food.", sent
    assert len((await ask("GET", records, guest["token"]))[1]["records"]["Transaction"]) == before + 1
    assert await bridge.integrations.food.search_food("kohlrabi") is None  # no request to Open Food Facts
    assert (await ask("POST", "/api/auth/refresh"))[0] == 200  # the cookie stays in the client
    assert (await ask("GET", records))[0] == 401
    bridge.socket(1, "", None)
    await asyncio.sleep(0.1)
    assert not bridge._sockets

asyncio.run(main())
print("ok")
"""


def test_the_browser_demo_answers_like_the_server(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([str(Path(__file__).parents[1]), str(BRIDGE)]))
    monkeypatch.setenv("AUTH_DB_PATH", str(tmp_path / "auth.db"))
    run = subprocess.run([sys.executable, "-c", SCRIPT], cwd=tmp_path, capture_output=True, text=True, timeout=120)
    assert run.stdout.strip().endswith("ok"), run.stderr[-3000:]
