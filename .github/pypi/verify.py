# Copyright (c) Meta Platforms, Inc. and affiliates.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Check an installed fbthrift wheel in a fresh virtual environment.

1. The wheel holds exactly the modules that modules.txt lists. A release that
   adds or drops a module changes that file on purpose.
2. Each module imports, alone in its own interpreter.
3. No type stub names a module that the wheel does not hold.
4. A Thrift struct round-trips through each serialization protocol.
5. The thrift command compiles example.thrift, and a client calls a server with
   the code that it made.

Prints VERIFY: PASS or VERIFY: FAIL, and exits nonzero on a failure.
"""

import asyncio
import importlib.metadata
import subprocess
import sys
import sysconfig
import tempfile
import traceback
from pathlib import Path, PurePosixPath

EXPECTED = Path(__file__).with_name("modules.txt")
EXAMPLE = Path(__file__).with_name("example.thrift")
IMPORT_ONE = "import importlib, sys; importlib.import_module(sys.argv[1])"
TIMEOUT_SECONDS = 60


def module_name(path: PurePosixPath, suffixes: tuple[str, ...]) -> str | None:
    """The import name of a file the wheel installed, or None for other files."""
    if path.suffix not in suffixes:
        return None
    if path.parts[0].endswith((".dist-info", ".libs")):
        return None
    # types.cpython-312-x86_64-linux-gnu.so imports as types.
    stem = path.name.split(".")[0]
    parts = path.parts[:-1] if stem == "__init__" else (*path.parts[:-1], stem)
    return ".".join(parts)


def import_error(name: str) -> str | None:
    """Why a module does not import in a new interpreter, or None when it does."""
    try:
        run = subprocess.run(
            [sys.executable, "-c", IMPORT_ONE, name],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return f"still importing after {TIMEOUT_SECONDS} seconds"
    if run.returncode == 0:
        return None
    lines = run.stderr.strip().splitlines()
    return lines[-1] if lines else f"exit code {run.returncode}"


def round_trips() -> None:
    from apache.thrift.metadata.thrift_types import ThriftEnum
    from folly.iobuf import IOBuf
    from thrift.python.serializer import deserialize, Protocol, serialize

    value = ThriftEnum(name="Color", elements={1: "RED", 2: "BLUE"})
    for protocol in (Protocol.BINARY, Protocol.COMPACT, Protocol.JSON):
        data = serialize(value, protocol=protocol)
        back = deserialize(ThriftEnum, data, protocol=protocol)
        if back != value:
            raise AssertionError(f"{protocol.name}: {back!r} is not {value!r}")
        print(f"smoke: {protocol.name} round trip, {len(data)} bytes")
    if bytes(IOBuf(b"abc")) != b"abc":
        raise AssertionError("IOBuf lost its bytes")


def compile_example(folder: str) -> None:
    """Generate Python from example.thrift, and make it importable."""
    compiler = Path(sysconfig.get_path("scripts"), "thrift")
    command = [compiler, "--gen", "mstch_python", "-o", folder, EXAMPLE]
    subprocess.run(command, check=True, timeout=TIMEOUT_SECONDS)
    sys.path.insert(0, f"{folder}/gen-python")
    print("smoke: the thrift command compiled example.thrift")


async def client_calls_server(path: str) -> None:
    from demo.example.thrift_clients import Shop
    from demo.example.thrift_services import ShopInterface
    from demo.example.thrift_types import Color, Item
    from thrift.python.client import ClientType, get_client
    from thrift.python.server import ThriftServer

    class Handler(ShopInterface):
        async def paint(self, item: Item, color: Color) -> Item:
            return item(color=color)

    server = ThriftServer(Handler(), path=path)
    serving = asyncio.create_task(server.serve())
    try:
        await server.get_address()
        async with get_client(
            Shop,
            path=path,
            client_type=ClientType.THRIFT_ROCKET_CLIENT_TYPE,
        ) as client:
            got = await client.paint(Item(label="bike", sizes=[1, 2]), Color.BLUE)
    finally:
        server.stop()
        await serving
    want = Item(label="bike", sizes=[1, 2], color=Color.BLUE)
    if got != want:
        raise AssertionError(f"the client got {got!r}, not {want!r}")
    print("smoke: a client called a server, both from the generated code")


async def smoke() -> None:
    round_trips()
    with tempfile.TemporaryDirectory() as folder:
        compile_example(folder)
        await asyncio.wait_for(client_calls_server(f"{folder}/s"), TIMEOUT_SECONDS)


def main() -> int:
    dist = importlib.metadata.distribution("fbthrift")
    files = [PurePosixPath(str(f)) for f in dist.files or []]
    modules = {n for f in files if (n := module_name(f, (".py", ".so")))}
    stubs = {n for f in files if (n := module_name(f, (".pyi",)))}
    print(f"{dist.metadata['Name']} {dist.version}: {len(modules)} modules")

    problems = []
    expected = set(EXPECTED.read_text().split())
    problems += [f"MISSING {n}" for n in sorted(expected - modules)]
    problems += [f"UNEXPECTED {n}" for n in sorted(modules - expected)]
    problems += [f"STUB WITHOUT MODULE {n}" for n in sorted(stubs - modules)]
    errors = {n: e for n in sorted(modules) if (e := import_error(n))}
    problems += [f"IMPORT FAIL {n}: {e}" for n, e in errors.items()]
    print(f"imports: {len(modules) - len(errors)} ok, {len(errors)} failed")

    try:
        asyncio.run(smoke())
    except Exception:
        traceback.print_exc()
        problems.append("SMOKE FAIL: see the traceback")

    for problem in problems:
        print(problem)
    print("VERIFY:", "FAIL" if problems else "PASS")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
