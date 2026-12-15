"""Start and stop the local server."""

from __future__ import annotations

import asyncio
import contextlib
import os
import socket
import webbrowser
from collections.abc import Callable, Iterator
from types import FrameType
from typing import Any

import uvicorn

from vigie.engine import VigieEngine
from vigie.errors import StorageError
from vigie.models.config import Settings
from vigie_server.main import create_app
from vigie_server.runtime.app_runtime import Runtime
from vigie_server.security.session import LocalSession

HOST = "127.0.0.1"
DEFAULT_PORT = 8710


class _Server(uvicorn.Server):
    """Ends the event streams as soon as the stop is requested, instead of waiting for them."""

    def __init__(self, config: uvicorn.Config, on_exit: Callable[[], None]) -> None:
        super().__init__(config)
        self._on_exit = on_exit
        self.ready = asyncio.Event()

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        self.ready.set()

    def handle_exit(self, sig: int, frame: FrameType | None) -> None:
        self._on_exit()
        super().handle_exit(sig, frame)

    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        """Do not raise the signal again after a clean shutdown."""
        with super().capture_signals():
            yield
            self._captured_signals.clear()


def _bind(port: int) -> socket.socket:
    """Reserve the port first: the address is only announced once it is certain."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt":
            # Without this option, another program could listen on the same port.
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((HOST, port))
    except OSError:
        listener.close()
        raise StorageError(
            f"Le port {port} est déjà utilisé. Vigie est peut-être déjà ouvert, sinon choisissez "
            "un autre port avec --port."
        ) from None
    return listener


def ignore_closed_pages(loop: asyncio.AbstractEventLoop, context: dict[str, Any]) -> None:
    """A page closed by the browser is not an error of Vigie.

    On Windows, asyncio reports it with a traceback while it ends the connection.
    Every other error is still reported.
    """
    callback = getattr(context.get("handle"), "_callback", None)
    if (
        isinstance(context.get("exception"), ConnectionResetError)
        and getattr(callback, "__name__", "") == "_call_connection_lost"
    ):
        return
    loop.default_exception_handler(context)


async def serve(
    settings: Settings,
    *,
    port: int = DEFAULT_PORT,
    monitor: bool = False,
    demo: bool = False,
    open_browser: bool = False,
    dev_origin: str | None = None,
    announce: Callable[[str], None] = print,
    token: str | None = None,
) -> None:
    """Serve the application until it is interrupted. The database is created if needed."""
    with _bind(port) as listener:
        port = listener.getsockname()[1]
        engine = await asyncio.to_thread(VigieEngine.open, settings, create=True)
        session = LocalSession(port, token)
        runtime = Runtime(engine)
        app = create_app(engine, session, port, runtime=runtime, dev_origin=dev_origin)
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(ignore_closed_pages)
        ending: set[asyncio.Task[None]] = set()

        def end_streams() -> None:
            loop.call_soon_threadsafe(lambda: ending.add(loop.create_task(runtime.end_streams())))

        config = uvicorn.Config(
            app,
            log_config=None,
            # The access log would contain the session token.
            access_log=False,
            server_header=False,
            proxy_headers=False,
            timeout_graceful_shutdown=5,
            ws="none",
        )
        server = _Server(config, end_streams)
        serving = asyncio.create_task(server.serve(sockets=[listener]))
        ready = asyncio.create_task(server.ready.wait())
        await asyncio.wait({serving, ready}, return_when=asyncio.FIRST_COMPLETED)
        ready.cancel()
        if server.started:
            if demo:
                await runtime.demo.start()
            if monitor:
                await runtime.main.monitor.start()
            base = dev_origin or f"http://{HOST}:{port}"
            destination = "&next=/demo/observatoire" if demo else ""
            address = f"{base}/session?token={session.token}{destination}"
            announce(address)
            if open_browser:
                await asyncio.to_thread(webbrowser.open, address)
        await serving
