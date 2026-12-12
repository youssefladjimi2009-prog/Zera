import asyncio
import threading

from core.lazy_runtime import LazyAssistantRuntime


class _UI:
    active_chat_id = "chat-1"

    def __init__(self):
        self.states = []
        self.logs = []
        self.on_text_command = None

    def set_state(self, state):
        self.states.append(state)

    def write_log(self, text):
        self.logs.append(text)


class _Assistant:
    def __init__(self, _ui, received, completed):
        self._loop = None
        self._shutdown_requested = False
        self._wake_enabled = False
        self._awake = True
        self._external_mic_only = False
        self.received = received
        self.completed = completed

    async def run(self):
        self._loop = asyncio.get_running_loop()
        while not self._shutdown_requested:
            await asyncio.sleep(0.01)

    def _on_text_command(self, text, chat_id=None):
        self.received.append((text, chat_id))
        self.completed.set()

    def request_shutdown(self):
        self._shutdown_requested = True


def test_runtime_stays_lazy_then_dispatches_voice_text_without_a_second_mic():
    ui = _UI()
    received = []
    completed = threading.Event()
    created = []

    def factory(window):
        assistant = _Assistant(window, received, completed)
        created.append(assistant)
        return assistant

    runtime = LazyAssistantRuntime(ui, factory)
    assert not runtime.running
    assert not created

    assert runtime.submit_voice_text("Turn on the lights")
    try:
        assert completed.wait(2.0)
        assert received == [("Turn on the lights", "chat-1")]
        assert created[0]._external_mic_only
    finally:
        runtime.request_shutdown()
        assert runtime.wait(2.0)


def test_runtime_refuses_submissions_after_shutdown():
    ui = _UI()
    runtime = LazyAssistantRuntime(ui, lambda _ui: None)
    runtime.request_shutdown()

    assert not runtime.submit_text("hello")
