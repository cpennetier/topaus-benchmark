"""The company's side of a task: its permitted record behind the episode's four tools, over HTTP.

It shows the record as it stood on the day of each look, and holds nothing about what was planted. The episode, the queries and
the tools are the benchmark's own modules, copied beside this file. Every accepted action is written to a log
as it happens; the agent has no way to write there."""
from __future__ import annotations

import argparse
import json
import sys
import threading
import traceback
from collections.abc import Callable, Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "src")]

import numpy as np  # noqa: E402
import pyarrow as pa  # noqa: E402
import pyarrow.compute as pc  # noqa: E402
from pyarrow import ipc  # noqa: E402

from topaus_bench import mcp  # noqa: E402
from topaus_bench.env import Episode, Pace  # noqa: E402
from topaus_bench.record import LISTS, Record, standing  # noqa: E402

LARGEST = 1 << 20       # bytes of one message
DIGITS = 18             # of one whole number; the tools' arithmetic stops at larger ones
CLOSE = "after_days"    # of a saved list, the day it was looked at


def _write(table: pa.Table, path: Path) -> None:
    with ipc.new_file(path, table.schema, options=ipc.IpcWriteOptions(compression="zstd")) as out:
        out.write_table(table)


def save(record: Record, lists: Mapping[int, Mapping[str, pa.Table]], records: Path) -> None:
    """Keep the permitted record to the last day, and the lists of people, teams and customers of every close that may be
    looked at, compressed."""
    records.mkdir(parents=True)
    for name, table in record.tables.items():
        if name not in LISTS:
            _write(table, records / f"{name}.arrow")
    for name in LISTS:
        _write(pa.concat_tables([t[name].append_column(CLOSE, pa.array(np.full(t[name].num_rows, day), pa.int32())) for day, t in sorted(lists.items())]).combine_chunks(),
               records / f"{name}.arrow")


def opened(records: Path, last: int) -> Callable[[int], Record]:
    """The record after some days, from what was saved. Only this side of the wire can read past the day it gives."""
    tables = {p.stem: ipc.open_file(p.read_bytes()).read_all() for p in sorted(records.iterdir())}
    full = Record(last, tables)

    def after(days: int) -> Record:
        lists = {name: tables[name].filter(pc.equal(tables[name][CLOSE], days)).drop_columns([CLOSE]).combine_chunks() for name in LISTS}
        return standing(full, days, lists)
    return after


class Unreadable(ValueError):
    """A message that no tool ever saw. It changes nothing and takes none of the watch's actions."""


def _whole(digits: str) -> int:
    if len(digits) > DIGITS:
        raise Unreadable(f"A number here has more than {DIGITS} digits.")
    return int(digits)


def heard(body: bytes) -> dict:
    """One message that the tools can read, or one sentence that says why they cannot."""
    try:
        message = json.loads(body, parse_int=_whole)
        json.dumps(message, ensure_ascii=False).encode()
    except Unreadable:
        raise
    except RecursionError:
        raise Unreadable("This message is nested too deeply.") from None
    except UnicodeEncodeError:
        raise Unreadable("This message holds half of a character, which cannot be written down.") from None
    except ValueError:
        raise Unreadable("This message is not JSON.") from None
    if not isinstance(message, dict):
        raise Unreadable("A message is one JSON object.")
    if not isinstance(params := message.get("params", {}), dict):
        raise Unreadable("The params of a message are a JSON object.")
    if not isinstance(params.get("name", ""), str):
        raise Unreadable("The name of a tool is text.")
    if not isinstance(params.get("arguments", {}), dict):
        raise Unreadable('The arguments of a tool are a JSON object, as in {"days": 30}.')
    if message.get("method") == "tools/call" and "id" not in message:
        raise Unreadable("A call has an id, or its answer could not be sent back.")
    return message


def serve(folder: Path, log: Path, address: tuple[str, int]) -> ThreadingHTTPServer:
    """Open the company on the first day of the watch and answer at /mcp. A log that exists belongs to an earlier episode."""
    told = json.loads((folder / "episode.json").read_text(encoding="utf-8"))
    with log.open("x", encoding="utf-8"):
        pass

    def write(event: dict) -> None:
        with log.open("a", encoding="utf-8") as out:
            out.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")

    pace = Pace(*told["pace"])
    episode = Episode("company", told["visits"], opened(folder / "records", told["visits"][-1]), told["problems"], told["ask"],
                      pace.budget(told["visits"]), listen=write, pace=pace)
    episode.reset()
    tools, one = mcp.Tools(episode), threading.Lock()

    class Door(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_: object) -> None:
            pass

        def say(self, status: int, body: bytes = b"") -> None:
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            if status >= 400:       # what was sent may not have been read
                self.send_header("connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def refuse(self, status: int, why: str) -> None:
            """Nobody is left without a sentence. This one stands where the protocol puts an error."""
            error = {"code": -32600 if status < 500 else -32603, "message": why}
            self.say(status, json.dumps({"jsonrpc": "2.0", "id": None, "error": error}).encode())

        def do_POST(self) -> None:
            length = self.headers.get("content-length", "")
            if not length.isdigit():
                return self.refuse(400, "A message says its length in content-length.")
            size = int(length)
            if self.path != "/mcp" or size > LARGEST:
                while size > 0 and (part := self.rfile.read(min(size, LARGEST))):   # a sender hears an answer once it is done
                    size -= len(part)
                return self.refuse(404, "The company answers at /mcp and nowhere else.") if self.path != "/mcp" else self.refuse(413, f"A message has at most {LARGEST:,} bytes.")
            try:
                message = heard(self.rfile.read(size))
            except Unreadable as why:
                return self.refuse(400, str(why))
            with one:
                try:
                    reply = tools.answer(message)
                except Exception:  # noqa: BLE001 - the fault is written for the operator, and the agent is told whose it is
                    traceback.print_exc()
                    return self.refuse(500, "The company failed on this call. The fault is the task's, not yours.")
            return self.say(202) if reply is None else self.say(200, json.dumps(reply, ensure_ascii=False).encode())

        def do_GET(self) -> None:       # the protocol's optional stream; this server never speaks first
            self.refuse(405, "The company speaks only when it is asked: send a POST to /mcp.")

    return ThreadingHTTPServer(address, Door)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    given = parser.parse_args()
    server = serve(HERE, given.log, (given.host, given.port))
    print(f"the company answers at http://{given.host}:{server.server_port}/mcp", flush=True)
    server.serve_forever()
