"""本机合成评审工作台；仅演练能力授权、角色投影与收件封存。"""
import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import secrets
import sys
from threading import Lock
import time
from urllib.parse import parse_qsl

from engineering import v003_irrm as irrm

_LIFETIME = 7200
_MAX_FORM_BYTES = 2048
_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}", re.ASCII)


@dataclass(frozen=True)
class _Scope:
    principal: str
    role: str
    queue: str


@dataclass(frozen=True)
class _Session:
    scope: _Scope
    csrf: str
    deadline: float


def _token():
    return secrets.token_urlsafe(32)


def _key(token):
    if type(token) is not str or not _TOKEN.fullmatch(token):
        raise PermissionError("invalid synthetic capability")
    return sha256(token.encode("ascii")).digest()


def _scopes():
    for queue in irrm.QUEUES:
        for role in irrm.ROLES:
            for principal in irrm._people(queue, role):
                yield _Scope(principal, role, queue)
    yield _Scope(irrm.CUSTODIAN, "custodian", "all")


class CapabilityReview:
    """Trusted-process exercise backend; credentials never contain role claims."""

    def __init__(self):
        self._drill = irrm.ReviewDrill()
        self._lock = Lock()
        self._pending = {}
        self._sessions = {}
        self._audit = Counter()
        self._issued = False
        self._deadline = time.monotonic() + _LIFETIME
        self._receipt = None

    def issue_invites(self):
        """One trusted operator call; invitation plaintext retained by caller only."""
        with self._lock:
            if self._issued or time.monotonic() >= self._deadline:
                raise PermissionError("already issued or expired")
            self._issued = True
            result = {}
            for scope in _scopes():
                invite = _token()
                while _key(invite) in self._pending:
                    invite = _token()
                self._pending[_key(invite)] = scope
                result[scope.principal] = invite
            return result

    def redeem(self, invite):
        with self._lock:
            try:
                digest = _key(invite)
                if time.monotonic() >= self._deadline or digest not in self._pending:
                    raise PermissionError("invalid synthetic invitation")
            except PermissionError:
                self._audit["login_rejected"] += 1
                raise PermissionError("invalid synthetic invitation") from None
            scope = self._pending.pop(digest)
            token = _token()
            while _key(token) in self._sessions or _key(token) in self._pending or _key(token) == digest:
                token = _token()
            self._sessions[_key(token)] = _Session(scope, _token(), self._deadline)
            self._audit["login_accepted"] += 1
            return token

    def _session(self, token):
        # Called only while holding the service lock; no out-of-band role input.
        try:
            key = _key(token)
            session = self._sessions.get(key)
            if session is None or time.monotonic() >= session.deadline:
                raise PermissionError("invalid synthetic session")
            return key, session
        except PermissionError:
            self._audit["authorization_rejected"] += 1
            raise PermissionError("invalid synthetic session") from None

    def _mutation(self, token, csrf):
        key, session = self._session(token)
        if type(csrf) is not str or not _TOKEN.fullmatch(csrf) or not compare_digest(csrf, session.csrf):
            self._audit["authorization_rejected"] += 1
            raise PermissionError("invalid synthetic action nonce")
        return key, session

    def _rotate(self, key, session):
        self._sessions[key] = _Session(session.scope, _token(), session.deadline)

    def _scope_required(self, session, roles):
        if session.scope.role not in roles:
            self._audit["authorization_rejected"] += 1
            raise PermissionError("role does not allow this action")

    def snapshot(self, token):
        with self._lock:
            _, session = self._session(token)
            scope = session.scope
            state = {**irrm._banner("IRRM-LOCAL-CAPABILITY-REVIEW/1"),
                     "csrf": session.csrf, "role": scope.role, "queue": scope.queue}
            if scope.role == "custodian":
                state["custody"] = self._drill.summary(scope.principal)
                state["receipt"] = deepcopy(self._receipt)
                state["audit"] = dict(self._audit)
            else:
                state["tasks"] = self._drill.tasks(scope.principal)
            return state

    def submit(self, token, csrf, case, phase, observation):
        with self._lock:
            key, session = self._mutation(token, csrf)
            self._scope_required(session, irrm.ROLES)
            try:
                # ReviewDrill checks the actual allocation, next phase and
                # fixed codes. The caller cannot select or impersonate a role.
                self._drill.submit(session.scope.principal, case, phase, observation)
            except PermissionError:
                self._audit["authorization_rejected"] += 1
                raise PermissionError("case is not allocated to session") from None
            except ValueError:
                self._audit["submission_rejected"] += 1
                raise ValueError("synthetic action could not be recorded") from None
            self._rotate(key, session)
            self._audit["submission_accepted"] += 1

    def seal(self, token, csrf):
        with self._lock:
            key, session = self._mutation(token, csrf)
            self._scope_required(session, ("custodian",))
            if self._receipt is not None:
                self._audit["seal_rejected"] += 1
                raise ValueError("synthetic exercise already sealed")
            try:
                self._receipt = self._drill.seal(session.scope.principal)
            except ValueError:
                self._audit["seal_rejected"] += 1
                raise
            self._rotate(key, session)
            self._audit["seal_accepted"] += 1
            return deepcopy(self._receipt)

    def logout(self, token, csrf):
        with self._lock:
            key, _ = self._mutation(token, csrf)
            del self._sessions[key]
            self._audit["logout_accepted"] += 1


_STYLE = """
*{box-sizing:border-box}
:root{color-scheme:light}body{margin:0;background:#eef2f4;color:#132f3a;font:16px/1.6 system-ui,sans-serif}
main{max-width:56rem;padding:clamp(1rem,4vw,3rem) 1rem;margin:auto}
header{margin-bottom:1.5rem}h1,h2,p{margin-top:0}h1{font-size:clamp(1.8rem,4vw,2.5rem);line-height:1.2}
section{background:white;border:1px solid #97afb8;border-radius:16px;padding:1.3rem;margin:1rem 0}
.notice{border-left:4px solid #17637a;padding-left:.8rem}
label{display:block;font-weight:650;margin-bottom:.35rem}input{font:inherit}
input[type=password]{width:min(100%,30rem);border:1px solid #4b6572;border-radius:.6rem;padding:.6rem}
button{font:600 1rem system-ui,sans-serif;border:1px solid #18546b;background:#18546b;color:white;
border-radius:999px;padding:.75rem 1.05rem;margin:.4rem .4rem .2rem 0;min-height:44px;cursor:pointer}
button.secondary{background:white;color:#18546b}button:focus-visible,input:focus-visible{outline:3px solid #007e9b;outline-offset:3px}
button:hover{filter:brightness(.92)}button:disabled{cursor:default;background:#dbe3e6;color:#42565f;border-color:#9aafb6}
code{overflow-wrap:anywhere}.row{display:flex;gap:.7rem;flex-wrap:wrap}.eyebrow{font-weight:bold;color:#25586a}
meter{width:min(100%,26rem);height:1.5rem}dd{margin-left:0;margin-bottom:.7rem}dt{font-weight:650}
@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto}}
"""


def _hidden(name, value):
    return f'<input type="hidden" name="{escape(name)}" value="{escape(value, quote=True)}">'


def _form(path, fields, body):
    return f'<form action="{escape(path, quote=True)}" method="post">' + "".join(
        _hidden(name, value) for name, value in fields.items()) + body + '</form>'


def _document(body):
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>IRRM 合成评审演练</title><style>' + _STYLE + '</style></head><body><main>'
            '<header><p class="eyebrow">M-RIA · IRRM · 本机候选工程</p>'
            '<h1>双队列合成评审演练</h1><p class="notice"><strong>SYNTHETIC_CANDIDATE_ONLY</strong>。'
            '只含固定合成材料，不得用于真实身份、评分或科学准入。</p></header>'
            + body + '</main></body></html>')


def _login_page(path):
    return _document('<section><h2>领取已分配的演练任务</h2>'
                     '<p>使用本机操作者分配的一次性邀请。角色与队列由工作台决定。'
                     '请使用不同的浏览器会话模拟不同参与者。</p>'
                     + _form(path + "login", {},
                             '<label for="invite">一次性合成邀请</label>'
                             '<input id="invite" type="password" name="invite" required '
                             'autocomplete="off" minlength="43" maxlength="43" spellcheck="false">'
                             '<div><button>进入演练</button></div>')
                     + '</section>')


def _participant_page(path, state):
    labels = {"model": "模型组", "reference": "独立参照组"}
    queues = {"calibration": "校准队列", "validation": "验证队列"}
    section = (f'<section><h2>{labels[state["role"]]} · {queues[state["queue"]]}</h2>'
               '<p>只显示本会话当前获分配任务；既往观察值和其他组结果不可见。</p>')
    if not state["tasks"]:
        section += '<p id="complete">本合成会话的任务已完成。</p>'
    for task in state["tasks"]:
        section += ('<h3>当前阶段：<span id="phase">' + escape(task["phase"]) + '</span></h3>'
                    '<p>合成案件：<code>' + escape(task["case"]) + '</code></p>'
                    '<p>' + escape(task["evidence"]) + '</p>'
                    '<p>操作仅登记收件，固定观察码不存档为实际评分。</p>'
                    + _form(path + "submit",
                            {"csrf": state["csrf"], "case": task["case"], "phase": task["phase"]},
                            '<div class="row">'
                            '<button name="observation" value="SUPPORT">支持（演练）</button>'
                            '<button name="observation" value="OPPOSE">反对（演练）</button>'
                            '<button name="observation" value="INSUFFICIENT">资料不足（演练）</button>'
                            '</div>'))
    return _document(section + '</section>' + _logout_form(path, state))


def _logout_form(path, state):
    return _form(path + "logout", {"csrf": state["csrf"]},
                 '<button class="secondary">退出当前会话（失效邀请不可重用）</button>')


def _custody_page(path, state):
    report = state["custody"]
    done, expected = report["accepted"], report["expected"]
    section = ('<section id="custody-summary"><h2>独立保管员 · 收件管理</h2>'
               '<p>聚合收件，不读取观测值或个人身份。</p>'
               f'<p id="count"><strong>{done} / {expected}</strong> 个合成收件</p>'
               f'<meter max="{expected}" value="{done}" aria-label="合成收件进度"></meter><dl>')
    for key, label in (("calibration", "校准队列"), ("validation", "验证队列")):
        queue = report["queues"][key]
        section += f'<dt>{label}</dt><dd>{queue["accepted"]} / {queue["expected"]}</dd>'
    section += '</dl>'
    if state["receipt"] is not None:
        section += ('<p id="sealed"><strong>合成收件已封存。</strong> 非科学裁定。</p><p>摘要：<code>'
                    + escape(state["receipt"]["receipt_sha256"]) + '</code></p>')
    else:
        section += _form(path + "seal", {"csrf": state["csrf"]},
                         '<button' + (' disabled' if done != expected else '') + '>封存合成收件</button>')
    section += '<p>未取得真实 GJ-1；M05-E 未启动。</p></section>'
    section += '<section><h2>最小审计</h2><p>仅显示固定事件类型计数。</p><dl>'
    for event, count in sorted(state["audit"].items()):
        section += f'<dt>{escape(event)}</dt><dd>{count}</dd>'
    section += '</dl></section>'
    return _document(section + _logout_form(path, state))


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, review):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.review = review
        self.origin = f"http://127.0.0.1:{self.server_port}"
        self.expected_host = f"127.0.0.1:{self.server_port}"
        # Cookies are host-scoped, not port-scoped. A distinct random path
        # reduces accidental leakage to other local applications and sessions.
        self.base_path = f"/irrm/{secrets.token_hex(16)}/"
        self.cookie_name = "IRRMS_" + secrets.token_hex(8)

    def handle_error(self, request, client_address):
        # Avoid verbose tracebacks or request contents in local terminal logs.
        return None


class _Handler(BaseHTTPRequestHandler):
    server_version = "IRRM-Synthetic"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, format, *args):
        # No request URLs, cookies, credentials or bodies are logged.
        return None

    def _send(self, status, body="", headers=None):
        self.close_connection = True
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
                         "base-uri 'none'; frame-ancestors 'none'")
        # Chrome sends Origin: null on form navigation with no-referrer.
        # This page URL contains only the random instance path, not capabilities;
        # same-origin preserves the exact POST Origin and suppresses external Referers.
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(encoded)

    def send_error(self, code, message=None, explain=None):
        self._send(code, _document('<section><h2>请求未通过</h2>'
                                  '<p>请返回已分配的本机合成任务，再重试。</p></section>'))

    def _host_ok(self):
        # Server only binds loopback, but DNS rebinding and cross-origin requests
        # still require strict checks of the actual Host header.
        return self.headers.get_all("Host") == [self.server.expected_host]

    def _same_origin(self):
        return (self.headers.get_all("Origin") == [self.server.origin]
                and self.headers.get("Sec-Fetch-Site") not in ("cross-site", "same-site"))

    def _cookie(self):
        values = self.headers.get_all("Cookie", [])
        if len(values) > 1:
            raise PermissionError("ambiguous cookie")
        matching = [part.strip().partition("=")[2] for part in (values[0].split(";") if values else [])
                    if part.strip().partition("=")[0] == self.server.cookie_name]
        if len(matching) > 1:
            raise PermissionError("ambiguous cookie")
        return matching[0] if matching else None

    def _form_data(self, expected):
        lengths = self.headers.get_all("Content-Length")
        if (self.headers.get_all("Transfer-Encoding") is not None
                or self.headers.get_all("Content-Type") != ["application/x-www-form-urlencoded"]
                or lengths is None or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,4}", lengths[0])):
            raise ValueError("unexpected form")
        length = int(lengths[0])
        if not 0 < length <= _MAX_FORM_BYTES:
            raise ValueError("invalid form length")
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise ValueError("incomplete form")
        fields = parse_qsl(raw.decode("ascii"), keep_blank_values=True, strict_parsing=True,
                           encoding="utf-8", errors="strict", max_num_fields=5)
        value = dict(fields)
        if len(fields) != len(value) or set(value) != expected:
            raise ValueError("invalid form fields")
        return value

    def _redirect(self, cookie=None):
        headers = {"Location": self.server.base_path}
        if cookie is not None:
            headers["Set-Cookie"] = cookie
        self._send(303, headers=headers)

    def _cookie_value(self, token):
        return (f"{self.server.cookie_name}={token}; Path={self.server.base_path}; "
                "HttpOnly; SameSite=Strict; Max-Age=" + str(_LIFETIME if token else 0))

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403)
        if self.path != self.server.base_path:
            return self.send_error(404)
        try:
            token = self._cookie()
            if token is None:
                return self._send(200, _login_page(self.server.base_path))
            state = self.server.review.snapshot(token)
        except PermissionError:
            # Revoked/expired cookies may be cleared, but cannot authorize a task.
            return self._send(200, _login_page(self.server.base_path),
                              {"Set-Cookie": self._cookie_value("")})
        page = (_custody_page if state["role"] == "custodian" else _participant_page)
        return self._send(200, page(self.server.base_path, state))

    def do_POST(self):
        if not self._host_ok() or not self._same_origin():
            return self.send_error(403)
        base = self.server.base_path
        actions = {base + "login": {"invite"}, base + "submit": {"csrf", "case", "phase", "observation"},
                   base + "seal": {"csrf"}, base + "logout": {"csrf"}}
        if self.path not in actions:
            return self.send_error(404)
        try:
            form = self._form_data(actions[self.path])
            service = self.server.review
            if self.path == base + "login":
                token = service.redeem(form["invite"])
                return self._redirect(self._cookie_value(token))
            token = self._cookie()
            if self.path == base + "submit":
                service.submit(token, **form)
            elif self.path == base + "seal":
                service.seal(token, **form)
            else:
                service.logout(token, **form)
                return self._redirect(self._cookie_value(""))
        except PermissionError:
            return self.send_error(403)
        except (ValueError, UnicodeError, OSError):
            return self.send_error(400)
        return self._redirect()


def new_server():
    """Create an ephemeral, loopback-only synthetic service and operator invitations."""
    review = CapabilityReview()
    server = _Server(review)
    return server, review.issue_invites()


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Only the fixed local synthetic exercise is supported.\n")


def main(argv=None):
    _Parser(description=__doc__, allow_abbrev=False).parse_args(argv)
    if not sys.stdout.isatty():
        print("Use an interactive operator terminal; invitation codes are not logged or exported.", file=sys.stderr)
        return 2
    server, invitations = new_server()
    try:
        print("仅本机合成演练：", server.origin + server.base_path)
        print("以下为虚拟身份一次性邀请，仅分发给对应的合成会话；不要保存或分享浏览器 Cookie。")
        for label, ticket in invitations.items():
            print(f"  {label}: {ticket}")
        invitations.clear()
        print("Ctrl+C 停止并丢弃所有会话。")
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
