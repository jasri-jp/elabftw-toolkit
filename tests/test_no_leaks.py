"""コミットしてはいけないものの見張り（GitHub で公開しているので）。

pytest で流すと作業中のファイル（git が追っているもの）を、``python tests/test_no_leaks.py HEAD`` で
コミット済みの中身を見る（.githooks/pre-push が使う）。落ちるもの:

- API キー・トークン・秘密鍵（eLabFTW の API キー ``<番号>-<16 進>``・sk-…・ghp_…・glpat-…・AKIA…・BEGIN … PRIVATE KEY）
- 個人のホームのパス（C:\\Users\\<名前>・/c/Users/<名前>・/home/<名前>）。例は ``C:/Users/you/...`` のように書く
- IP アドレス（文書用の範囲 192.0.2.x・198.51.100.x・203.0.113.x と 127.x・0.0.0.0 だけよい。
  ほかに書いてよいものがあれば KNOWN_IPS に理由と一緒に足す）

git の外（sdist など）では飛ばす。
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOWN_IPS: set[str] = set()
EXAMPLE_HOMES = ("you", "yourname", "username", "user", "me", "ubuntu")   # 例として書く名前・サーバーのアカウント
_HOMES = "|".join(EXAMPLE_HOMES)
SECRET = [
    ("eLabFTW の API キー", r"\b\d{1,6}-[0-9a-f]{64,}\b"),
    ("OpenAI などの API キー", r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}"),
    ("Anthropic の API キー", r"\bsk-ant-[A-Za-z0-9_-]{10,}"),
    ("GitHub のトークン", r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    ("GitLab のトークン", r"\bglpat-[A-Za-z0-9_-]{15,}"),
    ("AWS のアクセスキー", r"\bAKIA[0-9A-Z]{16}\b"),
    ("秘密鍵", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("個人のホームのパス", r"\b[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}(?!(?:Public|Default|" + _HOMES + r")\b|<)[A-Za-z0-9_.-]+"
                         r"|(?:^|[\s\"'`(=])/(?:[a-z]/)?(?:home|Users)/(?!<)(?!(?:" + _HOMES + r")\b)[A-Za-z][A-Za-z0-9_.-]*"),
]
IP_RE = r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])"
DOC_IP = re.compile(r"^(127\.|0\.0\.0\.0$|192\.0\.2\.|198\.51\.100\.|203\.0\.113\.)")
SELF = "tests/test_no_leaks.py"


def ok_ip(ip: str) -> bool:
    return ip in KNOWN_IPS or bool(DOC_IP.match(ip))


def _grep(pattern: str, ref: str) -> list[str] | None:
    cmd = ["git", "-C", str(ROOT), "-c", "core.quotepath=false", "grep", "-nIP", pattern, *([ref] if ref else []), "--", ".", f":!{SELF}"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    if p.returncode not in (0, 1):
        return None         # git の外・git が無い
    return [line for line in p.stdout.splitlines() if line]


def find_leaks(ref: str = "") -> list[str] | None:
    lines = _grep("|".join(f"(?:{r})" for _, r in SECRET), ref)
    if lines is None:
        return None
    found = [f"{what}: {line[:200]}" for line in lines for what, r in SECRET if re.search(r, line)]
    for line in _grep(IP_RE, ref) or []:
        text = line.split(":", 3 if ref else 2)[-1]
        for ip in re.findall(IP_RE, text):
            if all(int(n) <= 255 for n in ip.split(".")) and not ok_ip(ip):   # 版の番号などは除く
                found.append(f"書いてよいか決めていない IP アドレス {ip}: {line[:200]}")
    return found


def test_patterns_catch_planted_values():
    home = SECRET[-1][1]
    assert re.search(SECRET[0][1], "ELABFTW_API_KEY=3-" + "a1" * 42)
    assert re.search(SECRET[1][1], 'key = "sk-proj-AbCdEfGhIjKlMnOpQrStUv12"')
    assert re.search(home, r"C:\Users\someone\x") and re.search(home, " /home/someone/x") and re.search(home, "PY=/c/Users/someone/x")
    assert not re.search(home, "C:/Users/you/eln-uploads") and not re.search(home, r"C:\Users\Public")
    assert not re.search(home, "https://example.org/a/home/poster.pdf")
    assert not ok_ip("192.168.5.5") and ok_ip("203.0.113.7") and ok_ip("127.0.0.1")


def test_no_leaks_in_tracked_files():
    import pytest
    leaks = find_leaks()
    if leaks is None:
        pytest.skip("git の作業ツリーではない")
    assert not leaks, "コミットしてはいけないもの:\n" + "\n".join(leaks[:30])


if __name__ == "__main__":
    ref = sys.argv[1] if len(sys.argv) > 1 else ""
    leaks = find_leaks(ref)
    if leaks is None:
        sys.exit("git grep が使えません")
    for line in leaks[:30]:
        print("   " + line)
    print(("NG" if leaks else "ok") + f"  {'コミット済みの中身' if ref else '作業中のファイル'}に、コミットしてはいけないものが"
          + (f" {len(leaks)} 件あります" if leaks else "無い"))
    sys.exit(1 if leaks else 0)
