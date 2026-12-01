"""Native close never treats missing, stale or timed-out replies as permission."""
import threading
import time
import re
from types import SimpleNamespace

import pytest
from capsule_review.desktop_close import DraftClose


class Window:
    confirm_close = True
    uid = 'generated-window'
    def __init__(self, answers):
        self.answers = iter(answers)
        self.calls = []
        self.call_lock = threading.Lock()
        self.running = self.max_running = 0
        self.destroyed = threading.Event()
        self.gui = SimpleNamespace(evaluate_js=self.evaluate)
    def evaluate(self, script, uid, parse):
        with self.call_lock:
            self.calls.append(script)
            self.running += 1
            self.max_running = max(self.max_running, self.running)
        try:
            value = next(self.answers)
            if isinstance(value, Exception): raise value
            if callable(value): return value()
            return value
        finally:
            with self.call_lock:
                self.running -= 1
    def destroy(self): self.destroyed.set()


def finish(controller):
    deadline = time.monotonic() + 2
    while controller.active and time.monotonic() < deadline: time.sleep(.005)
    assert not controller.active


@pytest.mark.parametrize('answer', [None, False, 'cancel', 'unrecognised', RuntimeError('fixture')])
def test_rejected_reply_keeps_window_open(answer):
    w = Window([answer, 'cancel'])
    close = DraftClose(w, 'http://127.0.0.1:8765/desktop-session?ticket=secret')
    assert close.request() is False
    finish(close)
    assert not w.destroyed.is_set() and w.confirm_close
    assert all('secret' not in call for call in w.calls)
    assert 'location.origin === "http://127.0.0.1:8765"' in w.calls[0]


@pytest.mark.parametrize('answers,closed', [(['close','close'],True), (['pending','close','close'],True), (['close','cancel'],False)])
def test_close_requires_final_consumption(answers, closed):
    w = Window(answers); close = DraftClose(w, 'http://127.0.0.1:123/')
    assert close.request() is False
    finish(close)
    assert w.destroyed.is_set() is closed


def test_pending_choice_expires_without_teardown():
    w = Window(['pending','cancel']); close = DraftClose(w, 'http://127.0.0.1:123/', timeout=0)
    close.request(); finish(close)
    assert not w.destroyed.is_set()
    assert '"abort"' in w.calls[-1]


def test_hung_toolkit_is_bounded_and_not_repeated():
    release = threading.Event()
    w = Window([lambda: release.wait(3)])
    close = DraftClose(w, 'http://127.0.0.1:123/', reply_timeout=.02)
    close.request(); finish(close)
    assert close.stalled and not w.destroyed.is_set()
    for _ in range(10): assert close.request() is False
    assert len(w.calls) == 1
    release.set()


def test_explicit_forced_shutdown_skips_negotiation():
    w = Window([]); w.confirm_close = False
    assert DraftClose(w, 'http://127.0.0.1:123/').request() is None
    assert not w.calls


class PausedReply:
    def __init__(self, answer):
        self.answer = answer
        self.started = threading.Event()
        self.release = threading.Event()

    def __call__(self):
        self.started.set()
        assert self.release.wait(3), 'test did not release the toolkit call'
        return self.answer


@pytest.fixture
def paused_reply():
    replies = []
    def create(answer):
        reply = PausedReply(answer)
        replies.append(reply)
        return reply
    yield create
    for reply in replies:
        reply.release.set()


def commands(window):
    return [re.search(r'window\.capsuleDesktopClose\("(\w+)","([0-9a-f]+)"\)', call).groups()
            for call in window.calls]


def wait_until(predicate):
    deadline = time.monotonic() + 2
    while not predicate() and time.monotonic() < deadline:
        time.sleep(.005)
    assert predicate()


def retry_after_return(controller, window):
    count = len(window.calls)
    # The toolkit callback can have returned just before its worker sets done.
    # Repeated user close attempts must eventually recover, without overlap.
    deadline = time.monotonic() + 2
    while len(window.calls) == count and time.monotonic() < deadline:
        assert controller.request() is False
        time.sleep(.005)
    assert len(window.calls) > count, 'close remained disabled after the toolkit recovered'
    finish(controller)


@pytest.mark.parametrize('prefix,command', [([], 'request'), (['pending'], 'poll'), (['close'], 'consume')])
def test_late_close_reply_is_retired_before_a_fresh_request(prefix, command, paused_reply):
    late = paused_reply('close')
    w = Window(prefix + [late, 'cancel', 'cancel', 'close', 'close'])
    close = DraftClose(w, 'http://127.0.0.1:123/', reply_timeout=.05)
    assert close.request() is False
    assert late.started.wait(1)
    finish(close)
    first = commands(w)
    nonce = first[-1][1]
    assert first[-1][0] == command
    assert close.stalled and not w.destroyed.is_set() and w.confirm_close
    for _ in range(20):
        assert close.request() is False
    assert commands(w) == first and w.max_running == 1

    late.release.set()
    wait_until(lambda: w.running == 0)
    assert not w.destroyed.is_set()
    retry_after_return(close, w)
    recovered = commands(w)[len(first):]
    assert recovered[0] == ('abort', nonce)
    assert recovered[1][0] == 'request' and recovered[1][1] != nonce
    assert len(recovered) == 2
    assert not close.stalled and not w.destroyed.is_set() and w.confirm_close
    assert w.max_running == 1

    # Only a new request and its matching consume may actually close the shell.
    assert close.request() is False
    finish(close)
    final = commands(w)[-2:]
    assert final[0][0] == 'request' and final[1] == ('consume', final[0][1])
    assert final[0][1] not in (nonce, recovered[1][1])
    assert w.destroyed.is_set()


def test_stalled_abort_retains_expired_nonce_until_confirmed_cleanup(paused_reply):
    late = paused_reply('close')
    cleanup = paused_reply('cancel')
    w = Window([late, cleanup, 'cancel', 'cancel'])
    close = DraftClose(w, 'http://127.0.0.1:123/', reply_timeout=.05)
    close.request()
    assert late.started.wait(1)
    finish(close)
    nonce = commands(w)[0][1]
    late.release.set()
    wait_until(lambda: w.running == 0)
    retry_after_return(close, w)
    assert cleanup.started.is_set() and close.stalled
    assert commands(w) == [('request', nonce), ('abort', nonce)]
    for _ in range(20):
        assert close.request() is False
    assert len(w.calls) == 2 and w.max_running == 1
    assert not w.destroyed.is_set()

    cleanup.release.set()
    wait_until(lambda: w.running == 0)
    retry_after_return(close, w)
    calls = commands(w)
    assert calls[:3] == [('request', nonce), ('abort', nonce), ('abort', nonce)]
    assert calls[3][0] == 'request' and calls[3][1] != nonce
    assert len(calls) == 4 and w.max_running == 1
    assert not close.stalled and not w.destroyed.is_set()


@pytest.mark.parametrize('unconfirmed', [None, 'close', RuntimeError('cleanup unavailable')])
def test_unconfirmed_abort_cannot_start_a_new_nonce(unconfirmed, paused_reply):
    late = paused_reply('close')
    w = Window([late, unconfirmed, 'cancel', 'cancel'])
    close = DraftClose(w, 'http://127.0.0.1:123/', reply_timeout=.05)
    close.request()
    assert late.started.wait(1)
    finish(close)
    nonce = commands(w)[0][1]
    late.release.set()
    wait_until(lambda: w.running == 0)
    retry_after_return(close, w)
    assert commands(w) == [('request', nonce), ('abort', nonce)]
    assert not w.destroyed.is_set() and w.confirm_close

    retry_after_return(close, w)
    calls = commands(w)
    assert calls[:3] == [('request', nonce), ('abort', nonce), ('abort', nonce)]
    assert calls[3][0] == 'request' and calls[3][1] != nonce
    assert len(calls) == 4 and not w.destroyed.is_set()


def test_closed_window_never_restarts_negotiation():
    w = Window([])
    close = DraftClose(w, 'http://127.0.0.1:123/')
    close.closed.set()
    assert close.request() is False
    finish(close)
    assert not w.calls
