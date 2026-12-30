"""Adaptive Resource Management & Hybrid CPU/GPU Orchestrator for Professoria V3.2.

Contract version: 1.0.0 (see RESOURCE_MANAGER_INTERFACE_V1.md).
Zero external dependencies (Python stdlib + Win32 ctypes + nvidia-smi + Ollama HTTP).
Multi-GPU ready without hardcoding GPU 0 or implementing unvalidated sharding.
"""

from __future__ import annotations

import collections
import ctypes
import heapq
import json
import os
import platform
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Any

from . import diagnostics

RESOURCE_MANAGER_CONTRACT_VERSION = "1.0.0"

# Measured on Windows 11 + GTX 1070 8GB WDDM (2026-12-13)
DEFAULT_WDDM_RESERVE_MB = 1200.0
MOE_35B_MIN_TOTAL_RAM_MB = 32000.0
MOE_35B_MIN_AVAIL_RAM_MB = 20500.0   # 16.06 GB model RAM + >=4.4 GB OS headroom
MOE_35B_MIN_USABLE_VRAM_MB = 5500.0  # 5.28 GB model VRAM + headroom


class Priority(IntEnum):
    P0_INTERACTIVE = 0
    P1_PREPARATION = 1
    P2_BACKGROUND = 2


class WorkloadType(str, Enum):
    LLM_CHAT = "llm_chat"
    LLM_STRUCTURED = "llm_structured"
    EMBEDDING = "embedding"
    OCR_DOC = "ocr_doc"
    TTS = "tts"
    STT = "stt"
    ILLUSTRATION_SVG = "illustration_svg"
    ILLUSTRATION_DIFFUSION = "illustration_diffusion"
    LAYOUT_CPU = "layout_cpu"
    QUALITY_CHECK = "quality_check"


class ProfileName(str, Enum):
    PERFORMANCE = "performance"
    BALANCED = "balanced"
    MAX_QUALITY = "max_quality"


class TaskStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REJECTED_BACKPRESSURE = "rejected_backpressure"
    FAILED = "failed"
    FALLBACK_APPLIED = "fallback_applied"


class BackpressureError(RuntimeError):
    """Raised when a bounded priority queue is full."""


class TaskCancelledError(RuntimeError):
    """Raised when a queued or active task is cancelled before completion."""


def _resident_runner_ctx(spec: "ModelSpec", max_ctx: int) -> int:
    """One runner context size for a GPU-resident dense model (R8C-NEW-21)."""
    if os.getenv("PROFESSEUR_OLLAMA_FIXED_4096", "").strip().lower() in {"1", "auto"}:
        return 0  # the explicit 4096 policy already gives every request the same size
    try:
        wanted = int(os.getenv("PROFESSEUR_RESIDENT_CTX", "8192"))
    except ValueError:
        wanted = 8192
    return min(wanted, max_ctx) if wanted > 0 else 0


@dataclass(frozen=True)
class ModelSpec:
    name: str
    params_b: float
    architecture: str            # "dense" | "moe" | "embedding"
    vram_4k_mb: float
    ram_mb: float = 0.0
    kv_extra_8k_mb: float = 400.0
    default_ctx: int = 4096
    max_safe_ctx: int = 8192
    cold_load_est_s: float = 10.0
    cpu_preferred: bool = False


# Empirically measured footprints on GTX 1070 8GB + 32GB DDR4-2133 (Q4_K_M / BF16)
MODEL_CATALOG: dict[str, ModelSpec] = {
    "llama3.2:3b": ModelSpec("llama3.2:3b", 3.2, "dense", vram_4k_mb=2442.0, kv_extra_8k_mb=280.0, cold_load_est_s=6.5),
    "phi4-mini:latest": ModelSpec("phi4-mini:latest", 3.8, "dense", vram_4k_mb=2957.0, kv_extra_8k_mb=320.0, cold_load_est_s=8.0),
    "phi4-mini": ModelSpec("phi4-mini:latest", 3.8, "dense", vram_4k_mb=2957.0, kv_extra_8k_mb=320.0, cold_load_est_s=8.0),
    "gemma3:4b": ModelSpec("gemma3:4b", 3.9, "dense", vram_4k_mb=2749.0, kv_extra_8k_mb=340.0, cold_load_est_s=10.3),
    "mistral:7b": ModelSpec("mistral:7b", 7.2, "dense", vram_4k_mb=4730.0, kv_extra_8k_mb=450.0, cold_load_est_s=12.1),
    "qwen2.5:7b-instruct": ModelSpec("qwen2.5:7b-instruct", 7.6, "dense", vram_4k_mb=4535.0, kv_extra_8k_mb=450.0, cold_load_est_s=12.3),
    "qwen3:8b": ModelSpec("qwen3:8b", 8.2, "dense", vram_4k_mb=5328.0, kv_extra_8k_mb=496.0, cold_load_est_s=13.5),
    "qwen3.6:latest": ModelSpec(
        "qwen3.6:latest", 35.5, "moe",
        vram_4k_mb=5276.0, ram_mb=16065.0, kv_extra_8k_mb=600.0,
        default_ctx=2048, max_safe_ctx=4096, cold_load_est_s=64.1,
    ),
    "qwen3.8-fable-cold-fusion:q4_k_m": ModelSpec(
        "qwen3.8-fable-cold-fusion:q4_k_m", 26.9, "dense",
        vram_4k_mb=5434.0, ram_mb=12549.0, kv_extra_8k_mb=700.0,
        default_ctx=2048, max_safe_ctx=2048, cold_load_est_s=54.9,
    ),
    "qwen2.5:1.5b": ModelSpec("qwen2.5:1.5b", 1.5, "dense", vram_4k_mb=1150.0, kv_extra_8k_mb=180.0, cold_load_est_s=3.5),
    "embeddinggemma:latest": ModelSpec(
        "embeddinggemma:latest", 0.31, "embedding",
        vram_4k_mb=0.0, ram_mb=661.0, default_ctx=2048, max_safe_ctx=2048,
        cold_load_est_s=1.5, cpu_preferred=True,
    ),
    "embeddinggemma": ModelSpec(
        "embeddinggemma:latest", 0.31, "embedding",
        vram_4k_mb=0.0, ram_mb=661.0, default_ctx=2048, max_safe_ctx=2048,
        cold_load_est_s=1.5, cpu_preferred=True,
    ),
}

PROFILE_CANDIDATES: dict[ProfileName, tuple[str, ...]] = {
    ProfileName.PERFORMANCE: ("llama3.2:3b", "phi4-mini:latest", "gemma3:4b"),
    ProfileName.BALANCED: ("mistral:7b", "qwen2.5:7b-instruct", "llama3.2:3b", "phi4-mini:latest"),
    ProfileName.MAX_QUALITY: ("qwen3.6:latest", "qwen3:8b", "mistral:7b", "qwen2.5:7b-instruct", "llama3.2:3b"),
}

FALLBACK_CHAIN: tuple[str, ...] = ("llama3.2:3b", "phi4-mini:latest", "gemma3:4b", "qwen2.5:1.5b")

CPU_ONLY_WORKLOADS: frozenset[WorkloadType] = frozenset(
    {
        WorkloadType.EMBEDDING,
        WorkloadType.OCR_DOC,
        WorkloadType.TTS,
        WorkloadType.STT,
        WorkloadType.ILLUSTRATION_SVG,
        WorkloadType.LAYOUT_CPU,
        WorkloadType.QUALITY_CHECK,
    }
)


@dataclass(frozen=True)
class GpuDevice:
    index: int
    name: str
    vram_total_mb: float
    vram_used_mb: float
    vram_free_mb: float
    util_pct: float
    temp_c: float
    power_w: float
    compute_cap: str = ""


@dataclass(frozen=True)
class ResidentModel:
    name: str
    size_mb: float
    vram_mb: float
    ram_mb: float
    context_length: int = 0


@dataclass(frozen=True)
class HardwareSnapshot:
    timestamp: float
    os_name: str
    cpu_physical_cores: int
    cpu_logical_cores: int
    cpu_util_pct: float
    ram_total_mb: float
    ram_used_mb: float
    ram_avail_mb: float
    ram_load_pct: int
    gpus: tuple[GpuDevice, ...] = ()
    resident_models: tuple[ResidentModel, ...] = ()

    @property
    def has_gpu(self) -> bool:
        return len(self.gpus) > 0

    def primary_gpu(self) -> GpuDevice | None:
        if not self.gpus:
            return None
        return max(self.gpus, key=lambda g: g.vram_free_mb)


@dataclass(frozen=True)
class ResourceRequest:
    task_id: str
    agent_role: str
    priority: Priority
    workload_type: WorkloadType
    requested_model: str = ""
    context_tokens: int = 4096
    max_output_tokens: int = 560
    allow_fallback: bool = True
    timeout_s: float = 60.0
    metadata: dict[str, Any] = field(default_factory=dict)
    # A preemptible task (P1/P2 work that can be redone) is interrupted when a P0
    # learner request has to wait for its lane (R8C-NEW-18). Its owner sees the
    # cancel event set with `preempted = True` and retries after the P0 turn.
    preemptible: bool = False


@dataclass
class ResourceAllocation:
    task_id: str
    status: TaskStatus
    effective_model: str
    device_mode: str                  # "gpu_full" | "cpu_only" | "hybrid_moe"
    gpu_indices: list[int]
    ollama_options: dict[str, Any]
    keep_alive: str | int
    fallback_applied: bool = False
    fallback_reason: str = ""
    estimated_vram_mb: float = 0.0
    estimated_ram_mb: float = 0.0
    admission_notes: list[str] = field(default_factory=list)
    cancel_event: threading.Event = field(default_factory=threading.Event)


@dataclass
class ExecutionMetrics:
    task_id: str
    agent_role: str
    priority: int
    workload_type: str
    model: str
    device_mode: str
    queue_wait_ms: float
    load_ms: float
    ttft_ms: float | None
    total_ms: float
    eval_tokens: int
    tok_s: float
    vram_peak_mb: float | None
    ram_peak_mb: float | None
    fallback_applied: bool
    cancelled: bool
    error: str = ""


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


def _filetime_to_int(ft: _FILETIME) -> int:
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


class _CpuSampler:
    """Fast non-blocking CPU % sampler using Win32 GetSystemTimes (no subprocess)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last: tuple[int, int, int] | None = None
        self._last_pct: float = 0.0

    def sample(self) -> float:
        if platform.system() != "Windows":
            return 0.0
        try:
            idle, kernel, user = _FILETIME(), _FILETIME(), _FILETIME()
            if not ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
            ):
                return self._last_pct
            cur = (_filetime_to_int(idle), _filetime_to_int(kernel), _filetime_to_int(user))
            with self._lock:
                if self._last is not None:
                    d_idle = cur[0] - self._last[0]
                    d_total = (cur[1] - self._last[1]) + (cur[2] - self._last[2])
                    if d_total > 0:
                        self._last_pct = round(max(0.0, min(100.0, 100.0 * (1.0 - d_idle / d_total))), 1)
                self._last = cur
                return self._last_pct
        except Exception:
            return self._last_pct


def _read_ram_stats() -> tuple[float, float, float, int]:
    if platform.system() == "Windows":
        try:
            st = _MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            total = round(st.ullTotalPhys / (1024 * 1024), 1)
            avail = round(st.ullAvailPhys / (1024 * 1024), 1)
            return total, round(total - avail, 1), avail, int(st.dwMemoryLoad)
        except Exception:
            pass
    return 16384.0, 8192.0, 8192.0, 50


def _read_nvidia_gpus() -> tuple[GpuDevice, ...]:
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=index,name,memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu,power.draw,compute_cap",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=3,
            stderr=subprocess.DEVNULL,
        ).strip()
        devices: list[GpuDevice] = []
        for line in out.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 9:
                continue
            def _flt(val: str) -> float:
                try:
                    return float(val)
                except ValueError:
                    return 0.0
            devices.append(
                GpuDevice(
                    index=int(_flt(parts[0])),
                    name=parts[1],
                    vram_total_mb=_flt(parts[2]),
                    vram_used_mb=_flt(parts[3]),
                    vram_free_mb=_flt(parts[4]),
                    util_pct=_flt(parts[5]),
                    temp_c=_flt(parts[6]),
                    power_w=_flt(parts[7]),
                    compute_cap=parts[8],
                )
            )
        return tuple(devices)
    except Exception:
        return ()


def _ollama_base_url() -> str:
    raw = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
    idx = raw.find("/api/")
    return raw[:idx] if idx != -1 else "http://127.0.0.1:11434"


def _read_ollama_ps() -> tuple[ResidentModel, ...]:
    try:
        req = urllib.request.Request(f"{_ollama_base_url()}/api/ps", headers={"Accept": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=2.5) as resp:
            payload = json.loads(resp.read(2_000_000).decode("utf-8"))
        out: list[ResidentModel] = []
        for item in payload.get("models", []):
            size = float(item.get("size") or 0) / (1024 * 1024)
            vram = float(item.get("size_vram") or 0) / (1024 * 1024)
            out.append(
                ResidentModel(
                    name=str(item.get("name") or ""),
                    size_mb=round(size, 1),
                    vram_mb=round(vram, 1),
                    ram_mb=round(max(0.0, size - vram), 1),
                    context_length=int(item.get("context_length") or 0),
                )
            )
        return tuple(out)
    except Exception:
        return ()


def _normalize_model_name(name: str) -> str:
    cleaned = (name or "").strip()
    if not cleaned:
        return ""
    if cleaned in MODEL_CATALOG:
        return MODEL_CATALOG[cleaned].name
    if ":" not in cleaned.rsplit("/", 1)[-1]:
        with_tag = f"{cleaned}:latest"
        if with_tag in MODEL_CATALOG:
            return MODEL_CATALOG[with_tag].name
    return cleaned


def _spec_for(model_name: str) -> ModelSpec:
    norm = _normalize_model_name(model_name)
    if norm in MODEL_CATALOG:
        return MODEL_CATALOG[norm]
    if model_name in MODEL_CATALOG:
        return MODEL_CATALOG[model_name]
    # Conservative default for unknown local models
    low = norm.lower()
    if "embed" in low:
        return ModelSpec(norm, 0.4, "embedding", vram_4k_mb=0.0, ram_mb=700.0, default_ctx=2048, cpu_preferred=True)
    if any(tok in low for tok in ("32b", "35b", "27b")):
        return ModelSpec(norm, 30.0, "dense", vram_4k_mb=5500.0, ram_mb=15000.0, default_ctx=2048)
    if any(tok in low for tok in ("14b", "12b")):
        return ModelSpec(norm, 13.0, "dense", vram_4k_mb=8500.0, ram_mb=2000.0, default_ctx=4096)
    if any(tok in low for tok in ("7b", "8b")):
        return ModelSpec(norm, 7.5, "dense", vram_4k_mb=4900.0, default_ctx=4096)
    return ModelSpec(norm, 3.5, "dense", vram_4k_mb=2800.0, default_ctx=4096)


def _keep_alive_seconds(value) -> float:
    """Parse an Ollama keep_alive value ('20m', '5m', '1m', seconds) to seconds."""
    if isinstance(value, (int, float)):
        return float(value) if value and value > 0 else 0.0
    text = str(value or "").strip().lower()
    if not text:
        return 0.0
    try:
        if text.endswith("m"):
            return float(text[:-1]) * 60.0
        if text.endswith("h"):
            return float(text[:-1]) * 3600.0
        if text.endswith("s"):
            return float(text[:-1])
        return float(text)
    except ValueError:
        return 0.0


@dataclass
class _QueueEntry:
    request: ResourceRequest
    enqueued_at: float
    seq: int
    ready_event: threading.Event = field(default_factory=threading.Event)
    cancelled: bool = False
    granted: bool = False


class _TaskEvent(threading.Event):
    """Cancel event of an admitted task; `preempted` tells a P0 preemption from a cancel."""

    def __init__(self) -> None:
        super().__init__()
        self.preempted = False


# Round 10 owner video test 2: a learner question is answered with two model calls (reply,
# then verification). Between them the preempted chapter preparation took the GPU back and
# had to be interrupted again (RM_PREEMPT twice per question, 14:45:31-14:45:46). Background
# work now waits while a learner call runs and for a short grace after it, so the turn's
# calls follow each other directly. The wait is bounded: background work is never starved.
_INTERACTIVE_LOCK = threading.Lock()
_INTERACTIVE_ACTIVE = [0]
_INTERACTIVE_LAST = [0.0]
INTERACTIVE_GRACE_S = float(os.getenv("PROFESSEUR_INTERACTIVE_GRACE_S", "4") or 4)
INTERACTIVE_HOLD_MAX_S = float(os.getenv("PROFESSEUR_INTERACTIVE_HOLD_MAX_S", "90") or 90)


_INTERACTIVE_HOOKS: list = []


def register_interactive_hook(hook) -> None:
    """hook() is called when a learner turn is about to use the local model, so other users
    of the graphics card (Agent 3's pictures) can give the memory back."""
    if hook not in _INTERACTIVE_HOOKS:
        _INTERACTIVE_HOOKS.append(hook)


_TEXT_HOOKS: list = []


def register_text_hook(hook) -> None:
    """hook() is called before background work loads a text model, so that the memory left on
    the graphics card is measured without Agent 3's picture model."""
    if hook not in _TEXT_HOOKS:
        _TEXT_HOOKS.append(hook)


def interactive_started(local_model: bool = False) -> None:
    with _INTERACTIVE_LOCK:
        _INTERACTIVE_ACTIVE[0] += 1
    for hook in list(_INTERACTIVE_HOOKS) if local_model else ():
        try:
            hook()
        except Exception:
            pass


def interactive_finished() -> None:
    with _INTERACTIVE_LOCK:
        _INTERACTIVE_ACTIVE[0] = max(0, _INTERACTIVE_ACTIVE[0] - 1)
        _INTERACTIVE_LAST[0] = time.monotonic()


def interactive_busy() -> bool:
    with _INTERACTIVE_LOCK:
        return (_INTERACTIVE_ACTIVE[0] > 0
                or time.monotonic() - _INTERACTIVE_LAST[0] < INTERACTIVE_GRACE_S)


def wait_for_interactive(cancel_check=None) -> float:
    """Block background work while a learner turn uses the model; returns the wait in s."""
    started = time.monotonic()
    while interactive_busy() and time.monotonic() - started < INTERACTIVE_HOLD_MAX_S:
        if cancel_check is not None:
            cancel_check()
        time.sleep(0.1)
    return time.monotonic() - started


_PREEMPT_HOOKS: list = []


def register_preempt_hook(hook) -> None:
    """hook(task_id) is called (outside lane locks) when a running task is preempted,
    so the inference layer can close its model connection at once (R8C-NEW-18)."""
    if hook not in _PREEMPT_HOOKS:
        _PREEMPT_HOOKS.append(hook)


def _notify_preempted(task_ids) -> None:
    for task_id in task_ids:
        for hook in list(_PREEMPT_HOOKS):
            try:
                hook(task_id)
            except Exception:
                pass
        try:
            diagnostics.log_event("RM_PREEMPT", "Tâche de fond interrompue pour une demande P0",
                                  level="INFO", task_id=task_id)
        except Exception:
            pass


class _BoundedPriorityLane:
    """Thread-safe bounded priority queue with P0 preemption, anti-starvation aging, and cancellation."""

    def __init__(
        self,
        name: str,
        max_concurrency: int = 1,
        queue_limits: dict[Priority, int] | None = None,
        aging_threshold_s: float = 15.0,
    ) -> None:
        self.name = name
        self._max_concurrency = max(1, max_concurrency)
        self._queue_limits = queue_limits or {
            Priority.P0_INTERACTIVE: 8,
            Priority.P1_PREPARATION: 12,
            Priority.P2_BACKGROUND: 16,
        }
        self._aging_threshold_s = aging_threshold_s
        self._lock = threading.Lock()
        self._active: dict[str, threading.Event] = {}
        self._active_meta: dict[str, tuple[Priority, bool]] = {}
        self.preemptions = 0
        self._waiting: list[_QueueEntry] = []
        self._by_id: dict[str, _QueueEntry] = {}
        self._seq = 0

    def _effective_key(self, entry: _QueueEntry, now: float) -> tuple[float, int]:
        prio = float(int(entry.request.priority))
        # Anti-starvation: P2 aged past threshold promotes gently toward P1, never above P0
        if entry.request.priority == Priority.P2_BACKGROUND:
            waited = now - entry.enqueued_at
            if waited >= self._aging_threshold_s:
                prio = max(0.5, prio - min(1.0, (waited - self._aging_threshold_s) / self._aging_threshold_s + 0.5))
        return (prio, entry.seq)

    def _dispatch_locked(self) -> None:
        now = time.monotonic()
        self._waiting = [e for e in self._waiting if not e.cancelled]
        while len(self._active) < self._max_concurrency and self._waiting:
            best_idx = min(range(len(self._waiting)), key=lambda i: self._effective_key(self._waiting[i], now))
            entry = self._waiting.pop(best_idx)
            self._by_id.pop(entry.request.task_id, None)
            entry.granted = True
            self._active[entry.request.task_id] = _TaskEvent()
            self._active_meta[entry.request.task_id] = (entry.request.priority, bool(entry.request.preemptible))
            entry.ready_event.set()

    def acquire(self, request: ResourceRequest) -> tuple[float, threading.Event]:
        t0 = time.monotonic()
        with self._lock:
            queued_same = sum(1 for e in self._waiting if not e.cancelled and e.request.priority == request.priority)
            limit = self._queue_limits.get(request.priority, 8)
            if len(self._active) >= self._max_concurrency and queued_same >= limit:
                raise BackpressureError(
                    f"File saturée ({self.name}, priorité {request.priority.name}, limite={limit})."
                )
            if len(self._active) < self._max_concurrency and not self._waiting:
                cancel_ev = _TaskEvent()
                self._active[request.task_id] = cancel_ev
                self._active_meta[request.task_id] = (request.priority, bool(request.preemptible))
                return 0.0, cancel_ev

            self._seq += 1
            entry = _QueueEntry(request=request, enqueued_at=t0, seq=self._seq)
            self._waiting.append(entry)
            self._by_id[request.task_id] = entry
            victims = []
            if request.priority == Priority.P0_INTERACTIVE:
                # P0 preemption (R8C-NEW-18): the learner must not wait for background
                # GPU work. Preemptible P1/P2 tasks holding the lane are interrupted.
                for task_id, (priority, preemptible) in self._active_meta.items():
                    event = self._active.get(task_id)
                    if (preemptible and priority != Priority.P0_INTERACTIVE and event is not None
                            and not event.is_set()):
                        event.preempted = True
                        event.set()
                        victims.append(task_id)
                self.preemptions += len(victims)
        if victims:
            _notify_preempted(victims)

        signalled = entry.ready_event.wait(timeout=max(0.1, request.timeout_s))
        wait_ms = round((time.monotonic() - t0) * 1000.0, 2)
        with self._lock:
            if entry.cancelled:
                raise TaskCancelledError(f"Tâche annulée avant exécution : {request.task_id}")
            if not signalled or not entry.granted:
                entry.cancelled = True
                self._by_id.pop(request.task_id, None)
                self._waiting = [e for e in self._waiting if e is not entry]
                raise TimeoutError(f"Délai d'attente dépassé ({self.name}) pour {request.task_id}")
            return wait_ms, self._active[request.task_id]

    def release(self, task_id: str) -> None:
        with self._lock:
            self._active.pop(task_id, None)
            self._active_meta.pop(task_id, None)
            self._dispatch_locked()

    def cancel(self, task_id: str) -> bool:
        with self._lock:
            entry = self._by_id.pop(task_id, None)
            if entry is not None:
                entry.cancelled = True
                entry.ready_event.set()
                self._waiting = [e for e in self._waiting if e is not entry]
                return True
            active_ev = self._active.get(task_id)
            if active_ev is not None:
                active_ev.set()
                return True
            return False

    def stats(self) -> dict[str, Any]:
        with self._lock:
            waiting = [e for e in self._waiting if not e.cancelled]
            return {
                "lane": self.name,
                "max_concurrency": self._max_concurrency,
                "active_count": len(self._active),
                "active_tasks": list(self._active.keys()),
                "preemptions": self.preemptions,
                "queued_total": len(waiting),
                "queued_by_priority": {
                    p.name: sum(1 for e in waiting if e.request.priority == p) for p in Priority
                },
            }


class RemoteSlotTimeout(TimeoutError):
    """No remote-API slot became free within the caller's admission window (CL-R8-08/11)."""


class RemoteAdmission:
    """Priority admission for paid remote API calls (CL-R8-11).

    Remote calls used to bypass ResourceManager: a budget counter of 1 let a P1
    preparation call hold the only slot while the interactive P0 turn slept through
    429 retries. This lane admits by priority (P0 first, then P1, P2, FIFO within a
    priority) and keeps the last slot for P0 when concurrency >= 2, so background
    preparation can never starve the learner's question. Running calls are not
    pre-empted: a P0 that cannot be admitted inside its short window falls back locally.
    """

    def __init__(self, max_concurrency: int = 2) -> None:
        self._cond = threading.Condition()
        self._max = max(1, int(max_concurrency))
        self._active: dict[str, Priority] = {}
        self._waiting: list[tuple[int, int, str]] = []  # (priority, seq, task_id)
        self._seq = 0
        self.admitted = 0
        self.timeouts = 0

    def set_max_concurrency(self, value: int) -> None:
        with self._cond:
            self._max = max(1, min(4, int(value)))
            self._cond.notify_all()

    @property
    def max_concurrency(self) -> int:
        return self._max

    def _fits(self, priority: Priority) -> bool:
        if len(self._active) >= self._max:
            return False
        if priority == Priority.P0_INTERACTIVE or self._max < 2:
            return True
        background = sum(1 for p in self._active.values() if p != Priority.P0_INTERACTIVE)
        return background < self._max - 1

    def _head_that_fits(self) -> str | None:
        for priority, _seq, task_id in sorted(self._waiting):
            if self._fits(Priority(priority)):
                return task_id
        return None

    def acquire(self, task_id: str, priority: Priority, timeout_s: float) -> float:
        started = time.monotonic()
        with self._cond:
            self._seq += 1
            item = (int(priority), self._seq, task_id)
            self._waiting.append(item)
            try:
                admitted = self._cond.wait_for(lambda: self._head_that_fits() == task_id,
                                               timeout=max(0.0, float(timeout_s)))
            finally:
                self._waiting.remove(item)
            if not admitted:
                self.timeouts += 1
                self._cond.notify_all()
                raise RemoteSlotTimeout(f"remote slot busy for {task_id} ({priority.name})")
            self._active[task_id] = priority
            self.admitted += 1
            self._cond.notify_all()
        return round((time.monotonic() - started) * 1000.0, 2)

    def release(self, task_id: str) -> None:
        with self._cond:
            self._active.pop(task_id, None)
            self._cond.notify_all()

    def stats(self) -> dict[str, Any]:
        with self._cond:
            return {"lane": "remote_api", "max_concurrency": self._max,
                    "active": {k: v.name for k, v in self._active.items()},
                    "queued": len(self._waiting), "admitted": self.admitted, "timeouts": self.timeouts}


class ResourceLease:
    """Context manager returned by ResourceManager.acquire()."""

    def __init__(
        self,
        manager: "ResourceManager",
        lane: _BoundedPriorityLane,
        allocation: ResourceAllocation,
        queue_wait_ms: float,
    ) -> None:
        self._manager = manager
        self._lane = lane
        self.allocation = allocation
        self.queue_wait_ms = queue_wait_ms
        self._released = False

    def __enter__(self) -> "ResourceLease":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()

    def release(self) -> None:
        if not self._released:
            self._released = True
            self._lane.release(self.allocation.task_id)


class ResourceManager:
    """Centralized adaptive resource manager for Professoria's 8 agents."""

    def __init__(
        self,
        *,
        default_profile: ProfileName | None = None,
        wddm_reserve_mb: float = DEFAULT_WDDM_RESERVE_MB,
        hardware_provider=None,
        ollama_unloader=None,
    ) -> None:
        self._lock = threading.Lock()
        self._wddm_reserve_mb = wddm_reserve_mb
        self._hardware_provider = hardware_provider
        self._ollama_unloader = ollama_unloader
        self._cpu_sampler = _CpuSampler()
        self._hw_cache: HardwareSnapshot | None = None
        self._hw_cache_ttl_s = 2.0

        env_prof = os.getenv("PROFESSEUR_RESOURCE_PROFILE", "").strip().lower()
        if default_profile is not None:
            self._profile = default_profile
        elif env_prof in {p.value for p in ProfileName}:
            self._profile = ProfileName(env_prof)
        else:
            # Preserve validated Agent 1 fast profile until balanced quality validation is approved
            self._profile = ProfileName.PERFORMANCE

        hw = self.snapshot_hardware(force_refresh=True)
        # Single GPU <= 10 GB VRAM -> strictly 1 resident LLM active at a time
        gpu_slots = max(1, len(hw.gpus)) if (hw.gpus and all(g.vram_total_mb >= 16000 for g in hw.gpus)) else 1
        cpu_slots = max(2, hw.cpu_physical_cores // 2)
        self._gpu_lane = _BoundedPriorityLane("gpu_llm", max_concurrency=gpu_slots)
        self._cpu_lane = _BoundedPriorityLane("cpu_utility", max_concurrency=cpu_slots)
        self.remote_lane = RemoteAdmission(max_concurrency=2)

        self._metrics: collections.deque[ExecutionMetrics] = collections.deque(maxlen=200)
        self._fallback_count = 0
        self._cancel_count = 0
        self._backpressure_count = 0
        self._last_gpu_model = ""
        self._last_gpu_text = float("-inf")
        self._last_residency_model = ""
        self._last_residency_until = 0.0

    def _preserve_active_residency(self, request, model_name, keep_alive):
        """Option C: background work on the same resident model never shortens an
        active P0/P1 residency window (P0=20m floor preserved)."""
        if request.priority != Priority.P2_BACKGROUND or not model_name:
            return keep_alive
        with self._lock:
            active = (bool(self._last_residency_model)
                      and _normalize_model_name(self._last_residency_model) == _normalize_model_name(model_name)
                      and time.monotonic() < self._last_residency_until)
        if active:
            return os.getenv("OLLAMA_KEEP_ALIVE", "20m")
        return keep_alive

    def snapshot_hardware(self, force_refresh: bool = False) -> HardwareSnapshot:
        now = time.monotonic()
        if not force_refresh and self._hw_cache is not None and (now - self._hw_cache.timestamp) < self._hw_cache_ttl_s:
            return self._hw_cache
        if self._hardware_provider is not None:
            snap = self._hardware_provider()
            self._hw_cache = snap
            return snap

        logical = os.cpu_count() or 4
        physical = max(1, logical // 2) if logical >= 4 else logical
        ram_total, ram_used, ram_avail, ram_pct = _read_ram_stats()
        snap = HardwareSnapshot(
            timestamp=now,
            os_name=platform.system(),
            cpu_physical_cores=physical,
            cpu_logical_cores=logical,
            cpu_util_pct=self._cpu_sampler.sample(),
            ram_total_mb=ram_total,
            ram_used_mb=ram_used,
            ram_avail_mb=ram_avail,
            ram_load_pct=ram_pct,
            gpus=_read_nvidia_gpus(),
            resident_models=_read_ollama_ps(),
        )
        self._hw_cache = snap
        return snap

    @staticmethod
    def _resident_gpu_spec(hw: HardwareSnapshot, name: str):
        """Return the resident model entry when it already occupies GPU VRAM."""
        normalized = _normalize_model_name(name)
        for model in hw.resident_models:
            if model.vram_mb > 0 and _normalize_model_name(model.name) == normalized:
                return model
        return None

    def _usable_vram_mb(self, hw: HardwareSnapshot, target_model: str = "") -> float:
        gpu = hw.primary_gpu()
        if gpu is None:
            return 0.0
        # Reclaim VRAM currently held by Ollama models (they can be reused or evicted)
        ollama_vram = sum(m.vram_mb for m in hw.resident_models)
        effective_free = min(gpu.vram_total_mb, gpu.vram_free_mb + ollama_vram)
        reserve = self._wddm_reserve_mb if (hw.os_name == "Windows" and gpu.vram_total_mb <= 12288) else 512.0
        return max(0.0, round(effective_free - reserve, 1))

    def _estimate_model_vram(self, spec: ModelSpec, ctx: int) -> float:
        extra = spec.kv_extra_8k_mb if ctx > 4096 else 0.0
        return round(spec.vram_4k_mb + extra, 1)

    def _can_admit_model(
        self,
        spec: ModelSpec,
        hw: HardwareSnapshot,
        ctx: int,
    ) -> tuple[bool, str, float, float]:
        if spec.architecture == "embedding" or spec.cpu_preferred:
            ok_ram = hw.ram_avail_mb >= (spec.ram_mb + 1024.0)
            return ok_ram, ("" if ok_ram else "RAM insuffisante pour embeddings CPU"), 0.0, spec.ram_mb

        usable_vram = self._usable_vram_mb(hw, spec.name)
        est_vram = self._estimate_model_vram(spec, ctx)
        resident = self._resident_gpu_spec(hw, spec.name) if hw.has_gpu else None
        if resident is not None and spec.architecture != "moe":
            # RC-3: the requested model is already loaded in GPU VRAM. Calling it needs
            # no additional load (0 MiB marginal), whereas downgrading to a fallback
            # model would load a second model and thrash VRAM mid-lesson.
            resident_ctx = resident.context_length or ctx
            extra = 0.0
            if resident_ctx > 0 and ctx > resident_ctx:
                extra = round(max(0.0, est_vram - resident.vram_mb)
                              * min(1.0, (ctx - resident_ctx) / max(ctx, 1)), 1)
            if extra <= usable_vram:
                return True, "", extra, 0.0

        # Conservative admission for 35.5B MoE hybrid
        if spec.architecture == "moe":
            if hw.ram_total_mb < MOE_35B_MIN_TOTAL_RAM_MB:
                return False, f"RAM totale ({hw.ram_total_mb:.0f} Mo) < 32 Go requis pour MoE 35.5B", est_vram, spec.ram_mb
            # Include reclaimable RAM from already resident Ollama models
            reclaim_ram = sum(m.ram_mb for m in hw.resident_models)
            effective_ram = hw.ram_avail_mb + reclaim_ram
            if effective_ram < MOE_35B_MIN_AVAIL_RAM_MB:
                return (
                    False,
                    f"RAM disponible ({effective_ram:.0f} Mo) < {MOE_35B_MIN_AVAIL_RAM_MB:.0f} Mo requis (protection OS Windows)",
                    est_vram,
                    spec.ram_mb,
                )
            if usable_vram < MOE_35B_MIN_USABLE_VRAM_MB:
                return (
                    False,
                    f"VRAM utilisable ({usable_vram:.0f} Mo) < {MOE_35B_MIN_USABLE_VRAM_MB:.0f} Mo requis pour MoE 35.5B",
                    est_vram,
                    spec.ram_mb,
                )
            return True, "", est_vram, spec.ram_mb

        # Large dense models (>12B) never admitted for live interactive GPU/hybrid on 8GB VRAM
        if spec.params_b >= 12.0 and usable_vram < est_vram:
            return (
                False,
                f"Modèle dense {spec.params_b:.1f}B dépasse la VRAM ({est_vram:.0f} > {usable_vram:.0f} Mo) : dégradation DDR4 prouvée",
                est_vram,
                spec.ram_mb,
            )

        if not hw.has_gpu:
            # Pure CPU fallback machine
            ok_ram = hw.ram_avail_mb >= (est_vram + 2048.0)
            return ok_ram, ("" if ok_ram else "RAM insuffisante en mode CPU"), 0.0, est_vram

        if est_vram <= usable_vram:
            return True, "", est_vram, 0.0
        return (
            False,
            f"VRAM insuffisante pour {spec.name} ({est_vram:.0f} Mo requis > {usable_vram:.0f} Mo disponibles après marge WDDM)",
            est_vram,
            0.0,
        )

    def evaluate_profile_safety(
        self,
        profile: ProfileName,
        *,
        installed_models: list[str] | None = None,
        hw: HardwareSnapshot | None = None,
    ) -> dict[str, Any]:
        snap = hw or self.snapshot_hardware()
        candidates = list(PROFILE_CANDIDATES[profile])
        if installed_models is not None:
            norm_installed = {_normalize_model_name(m) for m in installed_models}
            candidates = [c for c in candidates if _normalize_model_name(c) in norm_installed]
        admitted: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        for cand in candidates:
            spec = _spec_for(cand)
            ok, reason, vram, ram = self._can_admit_model(spec, snap, spec.default_ctx)
            entry = {"model": spec.name, "architecture": spec.architecture, "est_vram_mb": vram, "est_ram_mb": ram}
            if ok:
                admitted.append(entry)
            else:
                entry["reason"] = reason
                rejected.append(entry)
        # For max_quality, disable if neither MoE 35.5B nor 8B can be safely admitted
        safe = len(admitted) > 0
        if profile == ProfileName.MAX_QUALITY:
            max_models = {"qwen3.6:latest", "qwen3:8b"}
            safe = any(a["model"] in max_models for a in admitted)
        return {
            "profile": profile.value,
            "safe": safe,
            "admitted": admitted,
            "rejected": rejected,
            "usable_vram_mb": self._usable_vram_mb(snap),
            "ram_avail_mb": snap.ram_avail_mb,
        }

    def get_profile(self) -> ProfileName:
        with self._lock:
            return self._profile

    def set_profile(
        self,
        profile: ProfileName,
        *,
        installed_models: list[str] | None = None,
        hw: HardwareSnapshot | None = None,
    ) -> dict[str, Any]:
        safety = self.evaluate_profile_safety(profile, installed_models=installed_models, hw=hw)
        if not safety["safe"]:
            return {
                "accepted": False,
                "active_profile": self.get_profile().value,
                "reason": f"Profil '{profile.value}' désactivé : ressources matérielles insuffisantes pour garantir la stabilité.",
                "safety": safety,
            }
        with self._lock:
            self._profile = profile
        return {
            "accepted": True,
            "active_profile": profile.value,
            "safety": safety,
        }

    def _cpu_threads_budget(self, hw: HardwareSnapshot, priority: Priority) -> int:
        # Leave at least 1 physical core free for Windows + Browser UI + Voice
        base = max(2, hw.cpu_physical_cores - 1)
        if priority == Priority.P2_BACKGROUND:
            return max(2, min(base, hw.cpu_physical_cores - 2))
        return base

    def plan_allocation(
        self,
        request: ResourceRequest,
        *,
        installed_models: list[str] | None = None,
        hw: HardwareSnapshot | None = None,
    ) -> ResourceAllocation:
        snap = hw or self.snapshot_hardware()
        notes: list[str] = []

        # 1. CPU-preferred workloads (Embeddings, OCR, TTS, STT, SVG, Layout, Deterministic QC)
        if request.workload_type in CPU_ONLY_WORKLOADS:
            model_name = _normalize_model_name(request.requested_model) or (
                "embeddinggemma:latest" if request.workload_type == WorkloadType.EMBEDDING else ""
            )
            spec = _spec_for(model_name) if model_name else ModelSpec("", 0.0, "cpu", 0.0, 256.0, cpu_preferred=True)
            threads = self._cpu_threads_budget(snap, request.priority)
            opts: dict[str, Any] = {"num_gpu": 0, "num_thread": threads}
            if request.workload_type == WorkloadType.EMBEDDING:
                notes.append("Embedding exécuté sur CPU (num_gpu=0) : 0 MiB VRAM, zéro éviction LLM.")
            return ResourceAllocation(
                task_id=request.task_id,
                status=TaskStatus.QUEUED,
                effective_model=model_name,
                device_mode="cpu_only",
                gpu_indices=[],
                ollama_options=opts,
                keep_alive="2m" if request.workload_type == WorkloadType.EMBEDDING else 0,
                estimated_vram_mb=0.0,
                estimated_ram_mb=spec.ram_mb,
                admission_notes=notes,
            )

        # 2. LLM workloads (Model sharing + profile candidates + conservative fallback)
        profile = self.get_profile()
        norm_installed = {_normalize_model_name(m) for m in installed_models} if installed_models is not None else None

        ordered_candidates: list[str] = []
        if request.requested_model:
            ordered_candidates.append(_normalize_model_name(request.requested_model))
        else:
            # Prefer already-resident model if it belongs to current profile (avoids 12s swap)
            prof_list = list(PROFILE_CANDIDATES[profile])
            resident_names = {_normalize_model_name(m.name) for m in snap.resident_models if m.vram_mb > 0}
            for r in prof_list:
                if _normalize_model_name(r) in resident_names:
                    ordered_candidates.append(r)
                    notes.append(f"Réutilisation du modèle résident en VRAM ({r}) : 0 s de bascule.")
                    break
            ordered_candidates.extend(prof_list)

        if request.allow_fallback:
            ordered_candidates.extend(FALLBACK_CHAIN)

        # Deduplicate while preserving order
        seen: set[str] = set()
        candidates: list[str] = []
        for c in ordered_candidates:
            nc = _normalize_model_name(c)
            if not nc or nc in seen:
                continue
            if norm_installed is not None and nc not in norm_installed:
                continue
            seen.add(nc)
            candidates.append(nc)

        if not candidates:
            candidates = [_normalize_model_name(request.requested_model) or "llama3.2:3b"]

        primary_choice = candidates[0]
        fallback_reasons: list[str] = []
        for idx, cand in enumerate(candidates):
            spec = _spec_for(cand)
            gpu_primary = snap.primary_gpu()
            max_ctx = spec.default_ctx if (spec.architecture == "moe" and gpu_primary and gpu_primary.vram_total_mb <= 10240) else spec.max_safe_ctx
            ctx = min(request.context_tokens or spec.default_ctx, max_ctx)
            # Never auto-admit MoE unless explicitly in MAX_QUALITY profile (or explicitly requested)
            if spec.architecture == "moe" and profile != ProfileName.MAX_QUALITY and not request.requested_model:
                continue
            ok, reason, est_vram, est_ram = self._can_admit_model(spec, snap, ctx)
            runner_ctx = _resident_runner_ctx(spec, max_ctx)
            if ok and snap.has_gpu and spec.architecture == "dense" and ctx < runner_ctx:
                # R8C-NEW-21: Ollama reloads its runner (2-4 s) whenever num_ctx changes, and a
                # long prompt asked for 8192 while every other call asked for 4096. A GPU-resident
                # dense model now always runs with one context size when that size fits.
                ok_runner, _, est_runner, est_ram_runner = self._can_admit_model(spec, snap, runner_ctx)
                if ok_runner:
                    ctx, est_vram, est_ram = runner_ctx, est_runner, est_ram_runner
                    notes.append(f"Contexte du moteur fixé à {runner_ctx} jetons (aucun rechargement entre requêtes).")
            if ok:
                if snap.has_gpu and self._resident_gpu_spec(snap, spec.name) is not None:
                    notes.append(f"Modèle {spec.name} déjà résident en VRAM : aucune bascule de modèle.")
                gpu = snap.primary_gpu()
                if not snap.has_gpu:
                    device_mode = "cpu_only"
                    gpu_indices: list[int] = []
                    num_gpu = 0
                elif spec.architecture == "moe":
                    device_mode = "hybrid_moe"
                    gpu_indices = [gpu.index] if gpu else []
                    num_gpu = -1  # Let Ollama place shared/attention layers on GPU and experts in RAM
                    notes.append("Mode hybride MoE admis avec garde-fou RAM+WDDM vérifié.")
                else:
                    device_mode = "gpu_full"
                    gpu_indices = [gpu.index] if gpu else []
                    num_gpu = 999  # Force 100% GPU layers to avoid DDR4-2133 penalty

                # A fully GPU-resident model gets the same thread count at every priority:
                # Ollama reloads its runner (2-4 s on this GPU) whenever num_thread changes,
                # so a P2-specific count cost every P0 turn after background work a full
                # model reload (R8C-NEW-19). CPU and hybrid runs keep the P2 reduction.
                thread_priority = Priority.P0_INTERACTIVE if device_mode == "gpu_full" else request.priority
                opts = {
                    "num_ctx": ctx,
                    "num_predict": request.max_output_tokens,
                    "num_gpu": num_gpu,
                    "num_thread": self._cpu_threads_budget(snap, thread_priority),
                }
                fallback_applied = idx > 0 or (bool(request.requested_model) and cand != primary_choice)
                # P0 and P1 share the 20-minute residency so a model prepared for an
                # upcoming lesson (P1) is still resident when the interactive session
                # (P0) starts; only P2 background work expires quickly.
                keep_alive: str | int = os.getenv("OLLAMA_KEEP_ALIVE", "20m") \
                    if request.priority in (Priority.P0_INTERACTIVE, Priority.P1_PREPARATION) else "5m"
                keep_alive = self._preserve_active_residency(request, spec.name, keep_alive)
                if spec.architecture == "moe":
                    keep_alive = "3m"  # Release 16 GB RAM promptly after idle
                return ResourceAllocation(
                    task_id=request.task_id,
                    status=TaskStatus.FALLBACK_APPLIED if fallback_applied else TaskStatus.QUEUED,
                    effective_model=spec.name,
                    device_mode=device_mode,
                    gpu_indices=gpu_indices,
                    ollama_options=opts,
                    keep_alive=keep_alive,
                    fallback_applied=fallback_applied,
                    fallback_reason="; ".join(fallback_reasons),
                    estimated_vram_mb=est_vram,
                    estimated_ram_mb=est_ram,
                    admission_notes=notes,
                )
            fallback_reasons.append(f"{cand}: {reason}")
            if not request.allow_fallback:
                break

        # Final safety fallback (CPU-only smallest candidate if GPU completely unavailable)
        last_spec = _spec_for(candidates[-1])
        return ResourceAllocation(
            task_id=request.task_id,
            status=TaskStatus.FALLBACK_APPLIED,
            effective_model=last_spec.name,
            device_mode="cpu_only",
            gpu_indices=[],
            ollama_options={
                "num_ctx": min(request.context_tokens, 2048),
                "num_predict": request.max_output_tokens,
                "num_gpu": 0,
                "num_thread": self._cpu_threads_budget(snap, request.priority),
            },
            keep_alive=self._preserve_active_residency(
                request, last_spec.name,
                os.getenv("OLLAMA_KEEP_ALIVE", "20m") if request.priority != Priority.P2_BACKGROUND else "1m"),
            fallback_applied=True,
            fallback_reason="; ".join(fallback_reasons) or "Saturation mémoire : repli CPU de secours",
            estimated_vram_mb=0.0,
            estimated_ram_mb=last_spec.vram_4k_mb,
            admission_notes=notes + ["Repli CPU d'urgence activé pour éviter un crash OOM."],
        )

    def acquire(
        self,
        request: ResourceRequest,
        *,
        installed_models: list[str] | None = None,
        hw: HardwareSnapshot | None = None,
    ) -> ResourceLease:
        lane = self._cpu_lane if request.workload_type in CPU_ONLY_WORKLOADS else self._gpu_lane
        if lane is self._gpu_lane:
            self._last_gpu_text = time.monotonic()
            # Before the plan: the model is chosen from the memory that is free. A learner stops
            # the picture being drawn; background work lets it finish.
            learner = request.priority == Priority.P0_INTERACTIVE
            for hook in list(_INTERACTIVE_HOOKS if learner else _TEXT_HOOKS):
                try:
                    hook()
                except Exception:
                    pass
        allocation = self.plan_allocation(request, installed_models=installed_models, hw=hw)
        try:
            wait_ms, cancel_ev = lane.acquire(request)
        except BackpressureError:
            with self._lock:
                self._backpressure_count += 1
            raise
        except TaskCancelledError:
            with self._lock:
                self._cancel_count += 1
            raise

        allocation.cancel_event = cancel_ev
        allocation.status = TaskStatus.RUNNING
        if allocation.fallback_applied:
            with self._lock:
                self._fallback_count += 1
            try:
                diagnostics.log_event("MODEL_FALLBACK", "Repli de modèle appliqué", level="WARNING",
                                      requested=request.requested_model or "auto",
                                      effective=allocation.effective_model,
                                      priority=request.priority.name,
                                      reason=(allocation.fallback_reason or "")[:400])
            except Exception:
                pass

        # Single-GPU mono-LLM hygiene: if switching LLM on <= 10GB GPU, unload previous GPU LLM cleanly
        if lane is self._gpu_lane and allocation.effective_model:
            with self._lock:
                prev = self._last_gpu_model
                self._last_gpu_model = allocation.effective_model
                if request.priority in (Priority.P0_INTERACTIVE, Priority.P1_PREPARATION):
                    self._last_residency_model = allocation.effective_model
                    self._last_residency_until = time.monotonic() + _keep_alive_seconds(allocation.keep_alive)
            if prev and prev != allocation.effective_model:
                snap = hw or self.snapshot_hardware()
                gpu = snap.primary_gpu()
                if gpu and gpu.vram_total_mb <= 10240:
                    diagnostics.log_event("OLLAMA_UNLOAD", "Déchargement planifié du modèle résident précédent",
                                          level="INFO", model=prev, replacement=allocation.effective_model,
                                          reason="changement de modèle sur GPU unique <= 10 Go")
                    self.unload_model(prev)

        return ResourceLease(self, lane, allocation, wait_ms)

    def gpu_text_recent(self, seconds: float = 4.0) -> bool:
        """True while a text model works on the graphics card, waits for it or just used it."""
        lane = self._gpu_lane.stats()
        if lane["active_count"] or lane["queued_total"]:
            self._last_gpu_text = time.monotonic()
        return time.monotonic() - self._last_gpu_text < seconds

    @contextmanager
    def picture_turn(self, timeout_s: float = 300.0):
        """The graphics card for one picture: never at the same time as a text model.

        Sharing it made both 5 to 40 times slower (43 s per drawing step)."""
        request = ResourceRequest(task_id=f"picture-{uuid.uuid4().hex}", agent_role="illustration",
                                  priority=Priority.P2_BACKGROUND, preemptible=True, timeout_s=timeout_s,
                                  workload_type=WorkloadType.ILLUSTRATION_DIFFUSION)
        self._gpu_lane.acquire(request)
        try:
            yield
        finally:
            self._gpu_lane.release(request.task_id)

    def cancel(self, task_id: str) -> bool:
        hit = self._gpu_lane.cancel(task_id) or self._cpu_lane.cancel(task_id)
        if hit:
            with self._lock:
                self._cancel_count += 1
        return hit

    def unload_model(self, model_name: str) -> bool:
        if not model_name:
            return False
        if self._ollama_unloader is not None:
            return bool(self._ollama_unloader(model_name))
        try:
            data = json.dumps({"model": model_name, "prompt": "", "keep_alive": 0, "stream": False}).encode("utf-8")
            req = urllib.request.Request(
                f"{_ollama_base_url()}/api/generate",
                data=data,
                headers={"Content-Type": "application/json"},
            )
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=15):
                return True
        except Exception:
            return False

    def unload_idle_models(self, keep: set[str] | None = None) -> list[str]:
        keep_norm = {_normalize_model_name(k) for k in (keep or set())}
        snap = self.snapshot_hardware(force_refresh=True)
        unloaded: list[str] = []
        for m in snap.resident_models:
            if _normalize_model_name(m.name) not in keep_norm:
                if self.unload_model(m.name):
                    unloaded.append(m.name)
        return unloaded

    def record_metrics(self, metrics: ExecutionMetrics) -> None:
        with self._lock:
            self._metrics.append(metrics)

    def diagnostics(self, *, installed_models: list[str] | None = None) -> dict[str, Any]:
        snap = self.snapshot_hardware(force_refresh=True)
        with self._lock:
            recent = list(self._metrics)
            profile = self._profile
            fb_count = self._fallback_count
            cancel_count = self._cancel_count
            bp_count = self._backpressure_count
            last_model = self._last_gpu_model

        tok_vals = [m.tok_s for m in recent if m.tok_s > 0]
        ttft_vals = [m.ttft_ms for m in recent if m.ttft_ms is not None]
        wait_vals = [m.queue_wait_ms for m in recent]

        return {
            "contract_version": RESOURCE_MANAGER_CONTRACT_VERSION,
            "enabled": os.getenv("PROFESSEUR_RESOURCE_MANAGER", "1").strip() != "0",
            "active_profile": profile.value,
            "last_gpu_model": last_model,
            "hardware": {
                "os": snap.os_name,
                "cpu_physical_cores": snap.cpu_physical_cores,
                "cpu_logical_cores": snap.cpu_logical_cores,
                "cpu_util_pct": snap.cpu_util_pct,
                "ram_total_mb": snap.ram_total_mb,
                "ram_used_mb": snap.ram_used_mb,
                "ram_avail_mb": snap.ram_avail_mb,
                "ram_load_pct": snap.ram_load_pct,
                "usable_vram_mb": self._usable_vram_mb(snap),
                "gpus": [
                    {
                        "index": g.index,
                        "name": g.name,
                        "vram_total_mb": g.vram_total_mb,
                        "vram_used_mb": g.vram_used_mb,
                        "vram_free_mb": g.vram_free_mb,
                        "util_pct": g.util_pct,
                        "temp_c": g.temp_c,
                        "power_w": g.power_w,
                        "compute_cap": g.compute_cap,
                    }
                    for g in snap.gpus
                ],
                "resident_models": [
                    {
                        "name": m.name,
                        "size_mb": m.size_mb,
                        "vram_mb": m.vram_mb,
                        "ram_mb": m.ram_mb,
                        "context_length": m.context_length,
                    }
                    for m in snap.resident_models
                ],
            },
            "profiles_safety": {
                p.value: self.evaluate_profile_safety(p, installed_models=installed_models, hw=snap)
                for p in ProfileName
            },
            "queues": {
                "gpu_llm": self._gpu_lane.stats(),
                "cpu_utility": self._cpu_lane.stats(),
                "remote_api": self.remote_lane.stats(),
            },
            "counters": {
                "recorded_runs": len(recent),
                "fallback_count": fb_count,
                "cancel_count": cancel_count,
                "backpressure_count": bp_count,
            },
            "performance_summary": {
                "avg_tok_s": round(sum(tok_vals) / len(tok_vals), 2) if tok_vals else None,
                "avg_ttft_ms": round(sum(ttft_vals) / len(ttft_vals), 1) if ttft_vals else None,
                "avg_queue_wait_ms": round(sum(wait_vals) / len(wait_vals), 1) if wait_vals else None,
            },
        }


_DEFAULT_MANAGER: ResourceManager | None = None
_DEFAULT_LOCK = threading.Lock()


def get_resource_manager() -> ResourceManager:
    global _DEFAULT_MANAGER
    with _DEFAULT_LOCK:
        if _DEFAULT_MANAGER is None:
            _DEFAULT_MANAGER = ResourceManager()
        return _DEFAULT_MANAGER


def reset_resource_manager_for_tests(manager: ResourceManager | None = None) -> ResourceManager:
    global _DEFAULT_MANAGER
    with _DEFAULT_LOCK:
        _DEFAULT_MANAGER = manager or ResourceManager()
        return _DEFAULT_MANAGER
