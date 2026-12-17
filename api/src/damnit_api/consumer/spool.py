"""Base class for durable per-campaign spool consumers.

The invariant every subclass must preserve (from hzdr/docs/architecture.md):

    A message is acked if and only if its event file exists, is complete
    (written + fsync'd), and the builder has been triggered.  An unclean
    shutdown between write and builder trigger means the event is on disk;
    the next builder run corrects the catalog automatically.

Concretely:
    1. claim  — fetch the next batch without committing the broker position
    2. write  — append each event to its campaign JSONL spool file atomically
                (dedup by event_id before writing)
    3. ack    — commit the broker position only after all writes are verified
    4. trigger — signal the builder (no-op stub here; subclasses may override)
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
from abc import ABC, abstractmethod
from collections.abc import Callable  # noqa: TC003
from dataclasses import dataclass, field
from pathlib import Path  # noqa: TC003
from typing import Any

from ..metadata.hzdr_event import UNASSIGNED_EXPERIMENT_ID, lint_metadata_keys

logger = logging.getLogger(__name__)

# Identity prefix used in the staged-identities set, matching the convention
# from asapo-for-hzdr-damnit/tools/local_message_suite.py.
_EVENT_ID_PREFIX = "event_id:"
_BROKER_ID_PREFIX = "broker_message_id:"
_SHA256_PREFIX = "sha256:"


def _message_identity(message: dict[str, Any]) -> str:
    """Stable dedup key for one event, preferring event_id."""
    event_id = message.get("event_id")
    if event_id:
        return f"{_EVENT_ID_PREFIX}{event_id}"
    broker = message.get("_broker")
    if isinstance(broker, dict) and broker.get("message_id") is not None:
        return f"{_BROKER_ID_PREFIX}{broker['message_id']}"
    return (
        _SHA256_PREFIX
        + hashlib.sha256(
            json.dumps(message, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    )


def _load_staged_identities(path: Path) -> set[str]:
    """Read all event identities already written to a JSONL spool file."""
    identities: set[str] = set()
    if not path.exists():
        return identities
    # "replace": bytes that are no text make one bad line, not a dead consumer.
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for lineno, raw in enumerate(fh, start=1):
            raw = raw.strip()
            if not raw:
                continue
            try:
                record = json.loads(raw)
            except json.JSONDecodeError as exc:
                logger.warning(
                    "Skipping corrupt JSONL line %s:%d: %s", path, lineno, exc
                )
                continue
            if isinstance(record, dict):
                identities.add(_message_identity(record))
    return identities


def _repair_torn_tail(path: Path) -> Path | None:
    """Make sure a spool file ends with a complete line before it grows.

    A crash (or a refused write) partway through an append leaves the last
    line without its newline. Appending to it would glue the next event onto
    the fragment, so the line stays invalid JSON and the builder refuses the
    whole spool (review finding R02). A tail that is valid JSON only lacks
    its newline and gets one. Anything else is moved, byte for byte, to a
    quarantine file beside the spool (``<name>.torn-<n>``) and the spool is
    truncated back to its last complete line; both are fsynced. Malformed
    lines *inside* the file are not touched here: they are history, and
    deciding about them is not this function's job.

    Returns the quarantine file, or None when nothing was moved.
    """
    if not path.exists():
        return None
    with path.open("rb+") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        if size == 0:
            return None
        fh.seek(size - 1)
        if fh.read(1) == b"\n":
            return None
        # Find the start of the unterminated tail (after the last newline).
        start = size
        chunk = 65536
        while start > 0:
            step = min(chunk, start)
            fh.seek(start - step)
            block = fh.read(step)
            cut = block.rfind(b"\n")
            if cut != -1:
                start = start - step + cut + 1
                break
            start -= step
        fh.seek(start)
        tail = fh.read()
        try:
            json.loads(tail.decode("utf-8"))
            complete = True
        except (UnicodeDecodeError, json.JSONDecodeError):
            complete = False
        if complete:
            fh.seek(0, os.SEEK_END)
            fh.write(b"\n")
            fh.flush()
            os.fsync(fh.fileno())
            logger.warning(
                "Spool %s ended without a newline; completed its last record", path
            )
            return None
        n = 1
        while (quarantine := path.with_name(f"{path.name}.torn-{n}")).exists():
            n += 1
        with quarantine.open("wb") as out:
            out.write(tail)
            out.flush()
            os.fsync(out.fileno())
        fh.truncate(start)
        fh.flush()
        os.fsync(fh.fileno())
    logger.warning(
        "Spool %s had a torn last record (%d bytes); moved it to %s and truncated "
        "the spool to its last complete line",
        path,
        len(tail),
        quarantine,
    )
    return quarantine


def _append_event_durable(path: Path, message: dict[str, Any]) -> None:
    """Append one event to a JSONL spool file and fsync before returning.

    Uses append mode so concurrent readers always see complete lines.
    fsync guarantees the line is on disk before the caller acks the broker.
    A torn tail left by an earlier crash is repaired first (R02).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    _repair_torn_tail(path)
    line = json.dumps(message, sort_keys=True) + "\n"
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line)
        fh.flush()
        os.fsync(fh.fileno())


# Directory (under each consumer's spool_dir) shared by every campaign for
# events that arrive as experiment_id "unassigned".
UNASSIGNED_SPOOL_DIR = "_unassigned"

_UNSAFE_SLUG_CHARS = re.compile(r"[^A-Za-z0-9._-]+")


def _campaign_slug(campaign: str | None) -> str:
    """Directory name for a campaign: spaces become ``_`` as before, and
    anything that could leave the spool directory (``/``, ``..``) is
    neutralised, because the name now comes from the message."""
    if not campaign:
        return "default"
    slug = _UNSAFE_SLUG_CHARS.sub("_", campaign.strip().replace(" ", "_")).strip("._")
    if not slug or slug == UNASSIGNED_SPOOL_DIR:
        return "default"
    return slug


@dataclass
class SpoolConfig:
    """Runtime config for one spool consumer instance."""

    campaign: str
    consumer_group: str
    spool_dir: Path
    poll_interval: float = 2.0
    batch_size: int = 10
    filename: str = "events.jsonl"
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def events_jsonl(self) -> Path:
        """Path to the campaign JSONL spool file consumed by the builder.

        The ASAPO path writes ``events.jsonl``; the Kafka trigger path overrides
        ``filename`` (e.g. ``trigger.jsonl``) so the builder can be pointed at it
        via ``--trigger-jsonl`` independently of the normalized event spool.
        """
        return self.spool_dir / _campaign_slug(self.campaign) / self.filename

    @property
    def unassigned_jsonl(self) -> Path:
        """Shared spool file for events whose ``experiment_id`` is ``unassigned``.

        Decision D1: a producer that does not know the campaign says so. Those
        events are not this consumer's campaign's to claim, so they land in
        ``<spool>/_unassigned/<filename>``, which every campaign's builder reads
        and routes at build time (resolution chain in reconcile_canonical_shots).
        """
        return self.spool_dir / UNASSIGNED_SPOOL_DIR / self.filename

    def campaign_jsonl(self, campaign: str) -> Path:
        """Path to the spool file for ``campaign`` (any campaign, not only ours)."""
        return self.spool_dir / _campaign_slug(campaign) / self.filename

    def path_for(self, message: dict[str, Any]) -> Path:
        """The spool file one message belongs in.

        The campaign is whatever the message says (maintainer ruling,
        2026-10-02), not the configured one: a message naming another
        campaign is spooled under that campaign. ``unassigned`` keeps going to
        the shared file (decision D1) and is resolved from LabFrog at build
        time. A message with no ``experiment_id`` falls back to the configured
        campaign. A single-campaign builder (``OUTPUT_NEXUS``) builds the
        configured campaign only; the multi-campaign one (``OUTPUT_ROOT``,
        ``campaign_builds.py``) builds every campaign folder found here.
        """
        experiment_id = message.get("experiment_id")
        if experiment_id == UNASSIGNED_EXPERIMENT_ID:
            return self.unassigned_jsonl
        if (
            isinstance(experiment_id, str)
            and _campaign_slug(experiment_id) != "default"
        ):
            return self.campaign_jsonl(experiment_id)
        return self.events_jsonl

    def all_spool_files(self) -> list[Path]:
        """Every spool file of this consumer, across campaigns (for dedup)."""
        found = set(self.spool_dir.glob(f"*/{self.filename}"))
        return sorted(found | {self.events_jsonl, self.unassigned_jsonl})


class HZDRSpoolConsumer(ABC):
    """Base claim/write/ack/dedup loop for one campaign spool.

    Subclasses implement `_claim` and `_ack`; the loop logic here is shared.
    """

    def __init__(self, config: SpoolConfig) -> None:
        self.config = config
        self._staged: set[str] = set()
        self._loaded = False
        # Optional dispatch hook; set by the lifespan wiring to notify the
        # debounced builder trigger.  Left None (no-op) unless auto-trigger is on.
        self.on_new_events_hook: Callable[[list[Path]], None] | None = None

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self._staged = set()
            for path in self.config.all_spool_files():
                _repair_torn_tail(path)
                self._staged |= _load_staged_identities(path)
            self._loaded = True

    def consume_one(self, message: dict[str, Any]) -> Path | None:
        """Write one message to the spool file if not already present.

        Returns the spool path on write, None if the message was a duplicate.
        Caller must ack the broker only after this returns without raising.
        """
        self._ensure_loaded()
        identity = _message_identity(message)
        if identity in self._staged:
            logger.debug("Dedup skip %s", identity)
            return None
        metadata = message.get("metadata")
        if isinstance(metadata, dict):
            for warning in lint_metadata_keys(metadata):
                logger.warning(
                    "hzdr-event-v1 metadata for event_id=%s: %s",
                    message.get("event_id", identity),
                    warning,
                )
        path = self.config.path_for(message)
        _append_event_durable(path, message)
        self._staged.add(identity)
        logger.info("Spooled %s → %s", identity, path)
        return path

    def on_new_events(self, paths: list[Path]) -> None:
        """Called after a batch is written and acked.

        Dispatches to ``on_new_events_hook`` when one is set (the debounced
        builder trigger); a no-op otherwise.  Subclasses may still override.
        """
        if self.on_new_events_hook is not None:
            self.on_new_events_hook(paths)

    @abstractmethod
    async def _claim(self) -> tuple[list[dict[str, Any]], Any]:
        """Return (messages, ack_token).  Must not advance broker position."""

    @abstractmethod
    async def _ack(self, token: Any) -> None:
        """Commit broker position.  Called only after all writes succeed."""

    async def _finish_batch(self, token: Any, written: list[Path]) -> None:
        """Commit a durable batch, then notify; neither failure loses events.

        Every event is on disk before this runs. A failed commit is only
        logged: the broker redelivers uncommitted records and dedup absorbs
        them, so the batch can be let go.
        """
        try:
            await self._ack(token)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Broker commit failed after a durable batch; continuing")
        if written:
            try:
                self.on_new_events(written)
            except Exception:
                logger.exception("New-events hook failed; the batch is already durable")

    async def run(self, stop: asyncio.Event) -> None:
        """Poll loop.  Exits cleanly when stop is set."""
        logger.info(
            "Spool consumer starting campaign=%s group=%s",
            self.config.campaign,
            self.config.consumer_group,
        )
        # A claimed batch stays claimed until every event in it is durable and
        # its position is committed. A refused write retries the *same*
        # batch instead of claiming the next one, whose commit would move
        # the group past the event that never reached disk (review finding
        # R01). Events already written are skipped on the retry by dedup.
        pending: tuple[list[dict[str, Any]], Any] | None = None
        written: list[Path] = []
        while not stop.is_set():
            try:
                if pending is None:
                    messages, token = await self._claim()
                    if not messages:
                        await asyncio.sleep(self.config.poll_interval)
                        continue
                    pending, written = (messages, token), []
                messages, token = pending
                for msg in messages:
                    path = self.consume_one(msg)
                    if path is not None:
                        written.append(path)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception(
                    "Spool consumer error; %s after the poll interval (nothing "
                    "is committed until the batch is durable)",
                    f"retrying the same {len(pending[0])}-event batch"
                    if pending
                    else "claiming again",
                )
                await asyncio.sleep(self.config.poll_interval)
                continue
            await self._finish_batch(token, written)
            pending = None
        logger.info("Spool consumer stopped")
