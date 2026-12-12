import sys
import uuid

from core.qt.QtCore import QCoreApplication, QEventLoop, QProcess, QTimer

from core.single_instance import SingleInstance


def test_second_process_routes_show_request_to_primary():
    app = QCoreApplication.instance() or QCoreApplication([])
    app_id = f"zera-test-{uuid.uuid4().hex}"
    primary = SingleInstance(app_id=app_id, include_working_directory=False)
    assert primary.is_primary
    assert primary.server_name.startswith("zera-")

    loop = QEventLoop()
    received = []
    primary.show_requested.connect(lambda: (received.append(True), loop.quit()))

    child = QProcess()
    output = []
    child.readyReadStandardOutput.connect(
        lambda: output.append(bytes(child.readAllStandardOutput()).decode("utf-8"))
    )
    script = (
        "from core.single_instance import SingleInstance; "
        f"app=SingleInstance(app_id={app_id!r}, include_working_directory=False); "
        "print(f'primary={app.is_primary}', flush=True); "
        "print(f'notified={app.notify_primary()}', flush=True); app.close()"
    )

    try:
        child.start(sys.executable, ["-c", script])
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        timeout.start(5000)
        loop.exec()
        child.waitForFinished(1000)
        output.append(bytes(child.readAllStandardOutput()).decode("utf-8"))
        assert any("primary=False" in part for part in output), output
        assert any("notified=True" in part for part in output), output
        assert received == [True]
    finally:
        if child.state() != QProcess.ProcessState.NotRunning:
            child.kill()
            child.waitForFinished(1000)
        primary.close()
