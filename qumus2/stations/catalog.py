"""Which module runs which job.

The stations list their jobs in contract v1 `describe().commands` (a whole-job
action is a command whose body is `{"action": flow, ...params, "job": {...}}`).
Before a station answers, the brain uses the known catalogue below, copied from
the simulated laboratory (qumus-simlab) so plans can be checked offline. A
connected station's describe() overrides it.

The catalogue also keeps each station's single molecule-level actions (v1
"molecules", qumus-lab's L4: `load_chip`, `load_stamp`, `pick_up`, ...): commands
whose describe summary starts with "L4", that are not jobs and not local-only.
The hands run one with `run_molecule` (agents/tools/molecules.py). They are only
known from a connected station's describe; there is no offline default list.

The reactor has no whole-job actions any more: it is a Lab Console station
(stations.yaml `adapter: console`) driven by the tools in qumus2/reactor/tools.py.
"""

from __future__ import annotations

import threading
from typing import Any

#: [default] whole-job actions and the module that offers them (qumus-simlab layout)
KNOWN_FLOWS: dict[str, str] = {
    "exfoliate_chips": "exfoliation",
    "place_chip_on_transfer_stage": "stacking",
    "search_chip": "stacking",
    "revisit_chip": "stacking",
    "stack_device": "stacking",
    "cool_experiment_stages": "stacking",
    "inspect_bench": "stacking",
    "prepare_reactor_pair": "stacking",
    "prepare_material_metal": "stacking",
}

#: job controls every module serves; not jobs themselves
JOB_CONTROLS = frozenset({
    "job_cancel", "job_retry", "job_reverify", "job_resume", "job_resume_all",
    "job_review_waiting", "job_status", "complete_experiment", "put_records",
})

#: describe summary prefix of a molecule-level action (qumus-lab, qumus-simlab)
MOLECULE_PREFIX = "L4"


def summary_of(spec: Any) -> str:
    """A command's one-line text: contract 2 `summary`, contract v1 `description`."""
    raw = getattr(spec, "raw", None) or {}
    return str(raw.get("summary") or raw.get("description") or "")


def is_molecule(name: str, spec: Any) -> bool:
    raw = getattr(spec, "raw", None) or {}
    return (name not in JOB_CONTROLS and not raw.get("job") and not getattr(spec, "local_only", False)
            and not getattr(spec, "ui_only", False) and summary_of(spec).startswith(MOLECULE_PREFIX))


class FlowCatalog:
    """flow name -> module; filled from describe() when stations answer."""

    def __init__(self, known: dict[str, str] | None = None) -> None:
        self._known = dict(KNOWN_FLOWS if known is None else known)
        self._described: dict[str, str] = {}
        self._schemas: dict[str, dict[str, Any]] = {}
        #: module -> molecule name -> {"summary", "params", "deadline_s"}
        self._molecules: dict[str, dict[str, dict[str, Any]]] = {}
        self._lock = threading.Lock()

    def learn(self, module: str, commands: dict[str, Any]) -> None:
        """Record the job actions one station's describe() lists."""
        with self._lock:
            for name in list(self._described):
                if self._described[name] == module:
                    del self._described[name]
            for name, spec in commands.items():
                if name in JOB_CONTROLS:
                    continue
                if name in self._known or getattr(spec, "raw", {}).get("job"):
                    self._described[name] = module
                    self._schemas[name] = getattr(spec, "params", None) or {}
            self._molecules[module] = {
                name: {"summary": summary_of(spec), "params": getattr(spec, "params", None) or {},
                       "deadline_s": (getattr(spec, "raw", None) or {}).get("deadline_s")}
                for name, spec in commands.items() if is_molecule(name, spec)}

    def module_of(self, flow: str) -> str | None:
        with self._lock:
            return self._described.get(flow) or self._known.get(flow)

    def flow_names(self, module: str | None = None) -> list[str]:
        with self._lock:
            merged = {**self._known, **self._described}
        return sorted(f for f, m in merged.items() if module is None or m == module)

    def schema(self, flow: str) -> dict[str, Any] | None:
        with self._lock:
            return self._schemas.get(flow)

    def molecules(self, module: str | None = None) -> dict[str, dict[str, dict[str, Any]]]:
        """module -> molecule name -> {summary, params, deadline_s}, as the stations described them."""
        with self._lock:
            return {m: {n: dict(v) for n, v in mols.items()} for m, mols in self._molecules.items()
                    if module is None or m == module}

    def molecule(self, module: str, name: str) -> dict[str, Any] | None:
        with self._lock:
            spec = self._molecules.get(module, {}).get(name)
            return dict(spec) if spec is not None else None


#: process-wide catalogue (plan checks use it before any station is connected)
CATALOG = FlowCatalog()
