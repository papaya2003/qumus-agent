"""Hands' single molecule-level actions (v1 "molecules", qumus-lab's L4).

A whole job (exfoliate_chips, search_chip, stack_device, ...) is a sequence of
molecules: chip onto the stage, load the stamp, find the touching point, pick
up, drop down, ... Each station lists the molecules it also offers one by one
(describe summary starting with "L4", stations/catalog.py). With these two tools
the hands can see that list and run one molecule:

    list_molecules                     what each connected station offers, with parameters
    run_molecule(module, action, ...)  one molecule; waits until it ends

The station checks the parameters and its own safety limits (SafetyGate) as for
any command; the brain sends its sample records first (put_records) and reads
the station's changes back right after. A molecule is not a job: it has no run,
no automatic checks or corrections and no recovery tools. Whole jobs stay the
normal way to work; a molecule is for a single step a person or the
orchestrator asks for.
"""

from __future__ import annotations

import asyncio
from typing import Any

from pydantic import BaseModel, Field

from qumus2.agents.tooling import ToolContext, ToolResult, qumus_tool
from qumus2.contract import ContractError, OutcomeUnknown


class ListMoleculesArgs(BaseModel):
    module: str | None = Field(None, description="Only this module (exfoliation, stacking); "
                               "empty = every connected module")


class RunMoleculeArgs(BaseModel):
    module: str = Field(description="Module that offers it, as list_molecules shows "
                        "(exfoliation or stacking)")
    action: str = Field(description="Molecule name exactly as list_molecules shows, e.g. load_chip")
    params: dict[str, Any] = Field(default_factory=dict, description="Its parameters, as "
                                   "list_molecules shows them (JSON object)")
    reason: str = Field(min_length=3, description="Why this single step: who asked for it, "
                        "or what it finishes")


def _no_molecules(ctx: ToolContext) -> ToolResult | None:
    if not callable(getattr(ctx.jobs, "molecules", None)):
        return ToolResult(status="error", summary="this laboratory connection has no single "
                          "molecule actions; use the job tools")
    return None


def _params_brief(schema: dict[str, Any]) -> dict[str, Any]:
    """A short view of a JSON schema for the model: name -> type/enum/range (required marked)."""
    required = set(schema.get("required") or [])
    out: dict[str, Any] = {}
    for name, prop in (schema.get("properties") or {}).items():
        prop = prop if isinstance(prop, dict) else {}
        brief = {k: prop[k] for k in ("type", "enum", "minimum", "maximum", "default", "unit")
                 if k in prop}
        if name in required:
            brief["required"] = True
        out[name] = brief
    return out


@qumus_tool("list_molecules",
            "List the single molecule-level actions (v1 molecules, the steps whole jobs are made "
            "of: load_chip, load_stamp, pick_up, drop_down, ...) each connected lab station "
            "offers, with what they do and their parameters. Read it before run_molecule.",
            agents={"hands", "orchestrator"}, kind="query")
async def list_molecules(args: ListMoleculesArgs, ctx: ToolContext) -> ToolResult:
    if (missing := _no_molecules(ctx)) is not None:
        return missing
    found = await asyncio.to_thread(ctx.jobs.molecules)
    if args.module:
        found = {m: v for m, v in found.items() if m == args.module}
    listing = {m: {n: {"does": spec["summary"], "params": _params_brief(spec["params"])}
                   for n, spec in sorted(mols.items())}
               for m, mols in sorted(found.items())}
    count = sum(len(v) for v in listing.values())
    if not count:
        return ToolResult(status="ok", summary="no connected station offers single molecules "
                          "(only whole jobs)", data={"molecules": listing})
    per = ", ".join(f"{m} {len(v)}" for m, v in listing.items() if v)
    return ToolResult(status="ok", summary=f"{count} molecules ({per})", data={"molecules": listing})


@qumus_tool("run_molecule",
            "Run ONE molecule-level action on a lab station (see list_molecules) and wait until "
            "it ends; a long one (heating, exfoliation) can take many minutes. Use it only for "
            "a single step that a person or the orchestrator asked for, or to finish one; "
            "for normal work use the whole job tools, which check and correct themselves. "
            "A molecule has no automatic checks, retries or recovery tools. The station "
            "enforces its own safety limits and refuses bad parameters.",
            agents={"hands"}, kind="hardware")
async def run_molecule(args: RunMoleculeArgs, ctx: ToolContext) -> ToolResult:
    if (missing := _no_molecules(ctx)) is not None:
        return missing
    what = {"module": args.module, "action": args.action, "params": args.params}
    try:
        data = await asyncio.to_thread(ctx.jobs.run_molecule, args.module, args.action, args.params)
    except KeyError as e:
        return ToolResult(status="error", summary=str(e.args[0] if e.args else e), data=what)
    except OutcomeUnknown as e:
        return ToolResult(status="needs_attention", summary=f"{args.action} on {args.module}: the "
                          f"answer was lost ({e}); it may or may not have run. Check list_samples "
                          "and the bench before anything else; do not send it again blindly.",
                          data=what)
    except (ValueError, ContractError) as e:
        return ToolResult(status="needs_attention", summary=f"{args.action} on {args.module} did "
                          f"not finish: {e}. Things may have moved part way; check list_samples "
                          "and report to the orchestrator.", data=what)
    return ToolResult(status="ok", summary=f"{args.action} on {args.module} done",
                      data={**what, "result": data})
