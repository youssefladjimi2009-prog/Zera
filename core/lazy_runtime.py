"""Start the existing assistant engine only after an explicit user request."""

from __future__ import annotations

import asyncio
import threading
from collections import deque
from typing import Callable


class LazyAssistantRuntime:
    """Own a background JarvisLive loop without opening its own microphone.

    The UI's local voice capture supplies transcribed text. Typed chat uses the
    same queue, provider settings, history, tools, permissions and response
    pipeline as the existing assistant runtime.
    """

    _MAX_PENDING = 20

    def __init__(self, ui, assistant_factory: Callable) -> None:
        self._ui = ui
        self._assistant_factory = assistant_factory
        self._assistant = None
        self._pending: deque[tuple[str, str, bool]] = deque()
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._closed = False

    @property
    def running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def submit_text(self, text: str, chat_id: str | None = None) -> bool:
        """Queue a typed request, starting model services only now."""
        return self._submit(text, chat_id, from_voice=False)

    def submit_voice_text(self, text: str, chat_id: str | None = None) -> bool:
        """Queue an explicitly captured and locally transcribed voice request."""
        return self._submit(text, chat_id, from_voice=True)

    def _submit(self, text: str, chat_id: str | None, *, from_voice: bool) -> bool:
        message = str(text or "").strip()
        if not message:
            return False
        target = str(chat_id or getattr(self._ui, "active_chat_id", "") or "")
        with self._lock:
            if self._closed:
                return False
            if len(self._pending) >= self._MAX_PENDING:
                self._report(
                    "The assistant is starting slowly. Please try again shortly."
                )
                return False
            self._pending.append((message, target, from_voice))
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._thread_main,
                    name="zera-assistant-runtime",
                    daemon=True,
                )
                self._thread.start()
        try:
            self._ui.set_state("THINKING")
        except Exception:
            pass
        return True

    def request_shutdown(self) -> None:
        """Request a clean stop; safe to call from Qt's aboutToQuit signal."""
        with self._lock:
            self._closed = True
            self._pending.clear()
            assistant = self._assistant
        if assistant is not None:
            self._request_assistant_shutdown(assistant)

    def wait(self, timeout: float = 5.0) -> bool:
        """Wait briefly for cleanup after the UI event loop has stopped."""
        with self._lock:
            thread = self._thread
        if thread is None or thread is threading.current_thread():
            return True
        thread.join(max(0.0, float(timeout)))
        return not thread.is_alive()

    def _thread_main(self) -> None:
        try:
            asyncio.run(self._run_async())
        except Exception as exc:
            self._report(f"Assistant runtime stopped: {type(exc).__name__}: {exc}")
        finally:
            with self._lock:
                if self._thread is threading.current_thread():
                    self._thread = None

    async def _run_async(self) -> None:
        try:
            assistant = self._assistant_factory(self._ui)
        except Exception as exc:
            self._report(
                f"Could not prepare the assistant: {type(exc).__name__}: {exc}"
            )
            with self._lock:
                self._pending.clear()
            return

        assistant._external_mic_only = True
        with self._lock:
            self._assistant = assistant
            closed = self._closed
        # JarvisLive installs callbacks in its constructor. Keep submissions
        # routed through this manager so startup and reconnect requests queue.
        self._ui.on_text_command = self.submit_text
        if closed:
            self._request_assistant_shutdown(assistant)
            return

        run_task = asyncio.create_task(assistant.run(), name="zera-assistant-loop")
        try:
            while not run_task.done():
                with self._lock:
                    closed = self._closed
                    pending = list(self._pending)
                    self._pending.clear()
                if closed:
                    self._request_assistant_shutdown(assistant)
                elif getattr(assistant, "_loop", None) is not None:
                    for message, chat_id, from_voice in pending:
                        if from_voice and getattr(assistant, "_wake_enabled", False):
                            if not getattr(assistant, "_awake", True):
                                assistant.wake("voice shortcut")
                        assistant._on_text_command(message, chat_id or None)
                else:
                    # Do not lose the first message while JarvisLive starts its
                    # asyncio loop. It is only drained after that loop exists.
                    if pending:
                        with self._lock:
                            self._pending.extendleft(reversed(pending))
                await asyncio.sleep(0.025)
            await run_task
        finally:
            if not run_task.done():
                self._request_assistant_shutdown(assistant)
                try:
                    await asyncio.wait_for(run_task, timeout=5.0)
                except Exception:
                    run_task.cancel()
                    await asyncio.gather(run_task, return_exceptions=True)
            with self._lock:
                if self._assistant is assistant:
                    self._assistant = None

    @staticmethod
    def _request_assistant_shutdown(assistant) -> None:
        try:
            request = getattr(assistant, "request_shutdown", None)
            if callable(request):
                request()
            else:
                assistant._shutdown_requested = True
        except Exception:
            pass

    def _report(self, message: str) -> None:
        try:
            self._ui.write_log(f"ERR: {message}")
            self._ui.set_state("ERROR")
        except Exception:
            pass
