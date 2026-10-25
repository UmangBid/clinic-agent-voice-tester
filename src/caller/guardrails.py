"""Safety checks that run before any call is placed.

ALLOWED_DESTINATION is the only number this project may ever dial. It is a constant on
purpose: it must never come from env vars, CLI flags or config files, and nothing may
override it. Do not change it.
"""

from __future__ import annotations

import ast
import json
import logging
import os
import re
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from caller.config import Caps, CostRates, Paths
    from caller.ledger import Ledger

ALLOWED_DESTINATION: Final[str] = "+18054398008"

log = logging.getLogger(__name__)


class GuardrailError(RuntimeError):
    """Base class for any guardrail refusal."""


class ForbiddenDestination(GuardrailError):
    """The requested number is not the one allowed destination."""


class KillSwitchEngaged(GuardrailError):
    """A STOP file exists or CALLER_KILL=1 is set."""


class CallLockHeld(GuardrailError):
    """Another call is already in progress."""


class CapExceeded(GuardrailError):
    """Call count or spend cap reached."""


# Destination checks

_E164_STRICT = re.compile(r"^\+[1-9][0-9]{7,14}$", re.ASCII)


def normalize_e164(number: str) -> str:
    """Validate that `number` is already strict E.164 and return it unchanged.

    Deliberately does no reformatting: national forms ("8054398008", "18054398008"),
    spaces, punctuation, surrounding whitespace, extensions, SIP or tel: URIs, DTMF
    characters and non-ASCII lookalike digits are all rejected. A dial guardrail should
    never guess what a malformed number was meant to be.
    """
    if not isinstance(number, str):
        raise ForbiddenDestination("Destination must be a string")
    if not number:
        raise ForbiddenDestination("Destination is empty")
    if not number.isascii():
        raise ForbiddenDestination("Destination contains non-ASCII characters")
    if not _E164_STRICT.fullmatch(number):
        raise ForbiddenDestination("Destination must be strict E.164 like +18055550100")
    return number


def assert_allowed_destination(number: str) -> str:
    """Raise ForbiddenDestination unless `number` is exactly ALLOWED_DESTINATION.

    Returns the constant itself, never the caller-supplied string.
    """
    normalized = normalize_e164(number)
    if normalized != ALLOWED_DESTINATION:
        raise ForbiddenDestination("Refusing to dial: not the allowed destination")
    return ALLOWED_DESTINATION


# Kill switch


def kill_switch_engaged(stop_file: Path) -> bool:
    return stop_file.exists() or os.environ.get("CALLER_KILL", "").strip() == "1"


def check_kill_switch(stop_file: Path) -> None:
    if kill_switch_engaged(stop_file):
        raise KillSwitchEngaged(
            f"Kill switch engaged ({stop_file.name} file present or CALLER_KILL=1). "
            "Remove it to allow calls."
        )


# Dial lock


@dataclass
class DialLock:
    """Exclusive file lock so only one call runs at a time.

    Uses O_CREAT | O_EXCL, which is atomic on every OS we care about. A lock older than
    `stale_after_s` is treated as left over from a crashed process and broken.
    """

    path: Path
    owner: str
    stale_after_s: float = 600.0
    _held: bool = False

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._break_if_stale()
        payload = json.dumps({"pid": os.getpid(), "owner": self.owner, "acquired_at": time.time()})
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise CallLockHeld(f"Another call holds {self.path}: {self._describe()}") from exc
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        self._held = True

    def release(self) -> None:
        if not self._held:
            return
        try:
            info = json.loads(self.path.read_text(encoding="utf-8"))
            if info.get("pid") == os.getpid() and info.get("owner") == self.owner:
                self.path.unlink(missing_ok=True)
        except (OSError, ValueError):
            log.warning("could not release dial lock cleanly", exc_info=True)
        self._held = False

    def __enter__(self) -> DialLock:
        self.acquire()
        return self

    def __exit__(self, *_: object) -> None:
        self.release()

    def _describe(self) -> str:
        try:
            info = json.loads(self.path.read_text(encoding="utf-8"))
            age = time.time() - float(info.get("acquired_at", 0))
            return f"owner={info.get('owner')} pid={info.get('pid')} age={age:.0f}s"
        except (OSError, ValueError):
            return "unreadable lock file"

    def _break_if_stale(self) -> None:
        if not self.path.exists():
            return
        try:
            info = json.loads(self.path.read_text(encoding="utf-8"))
            age = time.time() - float(info.get("acquired_at", 0))
        except (OSError, ValueError):
            age = time.time() - self.path.stat().st_mtime
        if age > self.stale_after_s:
            log.warning("breaking stale dial lock (age %.0fs)", age)
            self.path.unlink(missing_ok=True)


def lock_is_held(path: Path, stale_after_s: float = 600.0) -> bool:
    if not path.exists():
        return False
    return time.time() - path.stat().st_mtime <= stale_after_s


# Caps


def check_caps(ledger: Ledger, run_id: str, caps: Caps, costs: CostRates) -> None:
    """Refuse to dial past MAX_CALLS_TOTAL, MAX_CALLS_PER_RUN, or if the next call could
    exceed SPEND_CAP_USD."""
    calls_total = ledger.total_call_count()
    if calls_total >= caps.max_calls_total:
        raise CapExceeded(
            f"MAX_CALLS_TOTAL reached: {calls_total} calls placed across all runs "
            f"(cap {caps.max_calls_total}). Raise MAX_CALLS_TOTAL in .env only if you mean to "
            "spend more calls, or archive runs/ledger.json for a fresh budget."
        )
    calls_this_run = ledger.call_count(run_id)
    if calls_this_run >= caps.max_calls_per_run:
        raise CapExceeded(
            f"MAX_CALLS_PER_RUN reached ({calls_this_run}/{caps.max_calls_per_run}) "
            f"for run {run_id}"
        )
    spent = ledger.total_spend()
    if spent + costs.worst_case_call_usd > caps.spend_cap_usd:
        raise CapExceeded(
            f"SPEND_CAP_USD would be exceeded: spent ~${spent:.2f}, next call reserves "
            f"${costs.worst_case_call_usd:.2f}, cap ${caps.spend_cap_usd:.2f}"
        )


def preflight(ledger: Ledger, run_id: str, caps: Caps, costs: CostRates, paths: Paths) -> None:
    """Every check that must pass before a call is dispatched or dialed."""
    check_kill_switch(paths.stop_file)
    check_caps(ledger, run_id, caps, costs)
    offenders = find_banned_imports(paths.src)
    if offenders:
        listing = "; ".join(f"{p}:{n} {what}" for p, n, what in offenders)
        raise GuardrailError(f"Banned speech-to-speech or hosted-voice usage found: {listing}")


# Banned imports

# Built from pieces so this file never matches its own scan.
# Substrings banned in any imported name, attribute or bare name.
_BANNED_SUBSTRINGS: Final[tuple[str, ...]] = (
    "real" + "time",
    "multi" + "modal" + "agent",
    "gemini" + "live",
    "speech" + "tospeech",
)
# Hosted voice platforms, banned as top-level import roots only (short names collide otherwise).
_BANNED_MODULE_ROOTS: Final[frozenset[str]] = frozenset(
    {"v" + "api", "v" + "api_python", "ret" + "ell", "ret" + "ell_sdk", "bland", "bland_ai"}
)


def _is_banned(name: str) -> str | None:
    flat = name.lower().replace("_", "").replace("-", "")
    for sub in _BANNED_SUBSTRINGS:
        if sub in flat:
            return sub
    return None


def _banned_module_root(module: str) -> str | None:
    root = module.split(".")[0].lower()
    return root if root in _BANNED_MODULE_ROOTS else None


def _scan_tree(tree: ast.AST) -> Iterable[tuple[int, str]]:
    for node in ast.walk(tree):
        names: list[str] = []
        modules: list[str] = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
            names = list(modules)
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
            names = [node.module or ""] + [alias.name for alias in node.names]
        elif isinstance(node, ast.Attribute):
            names = [node.attr]
        elif isinstance(node, ast.Name):
            names = [node.id]
        for module in modules:
            root = _banned_module_root(module)
            if root:
                yield getattr(node, "lineno", 0), f"import of hosted voice platform {root!r}"
        for name in names:
            hit = _is_banned(name)
            if hit:
                yield getattr(node, "lineno", 0), f"{name!r} matches banned pattern {hit!r}"


def find_banned_imports(src_dir: Path) -> list[tuple[Path, int, str]]:
    """Scan Python files under src_dir for speech-to-speech or hosted-voice usage.

    Looks at imports, attribute access and bare names via the AST, so comments and
    docstrings that merely mention a banned product do not trigger it.
    """
    offenders: list[tuple[Path, int, str]] = []
    for path in sorted(src_dir.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError as exc:
            offenders.append((path, exc.lineno or 0, f"unparseable: {exc.msg}"))
            continue
        offenders.extend((path, lineno, what) for lineno, what in _scan_tree(tree))
    return offenders


# PII masking for logs

_MONTHS = (
    "january|february|march|april|may|june|july|august|september|october|november|december"
    "|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"
)
_PHONE_RE = re.compile(r"(?<![\w])\+?1?[\s.\-]?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}(?![\w])")
_DOB_RES = (
    re.compile(r"\b\d{1,2}[/\-.]\d{1,2}[/\-.](?:19|20)?\d{2}\b"),
    re.compile(r"\b(?:19|20)\d{2}-\d{2}-\d{2}\b"),
    re.compile(rf"\b(?:{_MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+(?:19|20)\d{{2}}\b", re.I),
)
_NAME_RE = re.compile(
    r"\b(my name is|name is|this is|patient|spelled)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z'\-]+)?)"
)


REDACTED = "[redacted]"


def redact(text: str, terms: Iterable[str]) -> str:
    """Replace each term (case-insensitive, whole words) with [redacted].

    The clinic agent says its vendor's name in its greeting, and the repo must never contain it.
    The terms come from REDACT_TERMS in .env, so the names themselves stay out of the code too.
    """
    for term in sorted((t.strip() for t in terms if t.strip()), key=len, reverse=True):
        # Letters may be spoken or transcribed with spaces or dots between them.
        pieces = [re.escape(ch) for ch in term if not ch.isspace()]
        pattern = r"\b" + r"[\s.\-]*".join(pieces) + r"\b"
        text = re.sub(pattern, REDACTED, text, flags=re.IGNORECASE)
        words = term.split()
        if len(words) >= 2:
            # STT can cut the last word off ("... part of Acme Voice L --"): all words but the
            # last, then anything starting with the last word's first letter.
            lead = r"\s+".join(re.escape(w) for w in words[:-1])
            cut = rf"\b{lead}\s+{re.escape(words[-1][0])}[\w.\-]*"
            text = re.sub(cut, REDACTED, text, flags=re.IGNORECASE)
    return text


def mask_pii(text: str, extra_names: Iterable[str] = ()) -> str:
    """Mask phone-, DOB- and name-like substrings. Over-masking is fine for logs."""
    out = _PHONE_RE.sub("[PHONE]", text)
    for rx in _DOB_RES:
        out = rx.sub("[DOB]", out)
    out = _NAME_RE.sub(lambda m: f"{m.group(1)} [NAME]", out)
    for name in extra_names:
        if name:
            out = re.sub(re.escape(name), "[NAME]", out, flags=re.I)
    return out


class PIIMaskingFilter(logging.Filter):
    """Logging filter that masks PII-like patterns in every record it sees."""

    def __init__(self, extra_names: Iterable[str] = ()) -> None:
        super().__init__()
        self._names = tuple(extra_names)

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # a bad format string should never kill logging
            return True
        record.msg = mask_pii(message, self._names)
        record.args = None
        return True


def setup_logging(level: int = logging.INFO, extra_names: Iterable[str] = ()) -> None:
    """Configure root logging with PII masking on every handler."""
    root = logging.getLogger()
    if not root.handlers:
        handler: logging.Handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
    root.setLevel(level)
    for handler in root.handlers:
        # Explicit, so a logger raised to DEBUG for the per-call LiveKit log stays off the console.
        handler.setLevel(level)
    # Its INFO level dumps every request with the account SID in the URL: noise, not signal.
    logging.getLogger("twilio.http_client").setLevel(logging.WARNING)
    pii_filter = PIIMaskingFilter(extra_names)
    for handler in root.handlers:
        if not any(isinstance(f, PIIMaskingFilter) for f in handler.filters):
            handler.addFilter(pii_filter)
