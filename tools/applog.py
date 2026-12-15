"""applog.py - 统一的日志输出：同时写控制台和 logs/ 下的文件。

GUI 用 pythonw 启动时没有控制台（sys.stdout 为 None），所以这里必须容忍 None，
否则 print 会直接抛异常。
"""
import datetime
import os
import sys

LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")


def log_path(prefix):
    os.makedirs(LOG_DIR, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    return os.path.join(LOG_DIR, "%s-%s.log" % (prefix, ts))


def timestamp():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Tee:
    """把写入同时送到原流和日志文件。原流可以是 None（pythonw）。"""

    def __init__(self, path, stream=None):
        self.path = path
        self.stream = stream
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.fh = open(path, "a", encoding="utf-8", errors="replace")

    def write(self, data):
        if not data:
            return 0
        if self.stream is not None:
            try:
                self.stream.write(data)
                self.stream.flush()
            except Exception:
                pass
        try:
            self.fh.write(data)
            self.fh.flush()
        except Exception:
            pass
        return len(data)

    def flush(self):
        try:
            self.fh.flush()
        except Exception:
            pass

    def isatty(self):
        return False

    def close(self):
        try:
            self.fh.close()
        except Exception:
            pass


def install(prefix, header_lines=None):
    """接管 stdout/stderr，返回 (path, original_stdout)。"""
    path = log_path(prefix)
    original = sys.stdout
    tee = Tee(path, sys.stdout)
    sys.stdout = tee
    sys.stderr = tee
    banner = ["=" * 68,
              "时间: %s" % timestamp(),
              "Python: %s" % sys.version.replace("\n", " "),
              "解释器: %s" % sys.executable,
              "工作目录: %s" % os.getcwd(),
              "日志文件: %s" % path]
    if header_lines:
        banner.extend(header_lines)
    banner.append("=" * 68)
    for line in banner:
        tee.write(line + "\n")
    return path, original


def note(msg):
    """往当前日志里写一条带时间戳的说明。"""
    out = sys.stdout
    try:
        out.write("[%s] %s\n" % (timestamp(), msg))
    except Exception:
        pass
