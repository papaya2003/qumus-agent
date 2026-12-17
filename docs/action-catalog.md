# Action catalog: every lab action, its level, and what the agents can see and call

Written 2026-12-17 from the code on `main`: qumus-agent `088fae7`, qumus-lab `76ff772`, qumus-simlab `e430518`,
and the frozen v1 source (`Qumus-v2/v1compare/v1`). The station lists come from each station's own `describe`
(qumus-lab `--demo`), the agent lists from the brain's tool registry (`qumus2/agents/tools`, `ToolRegistry.for_agent`).
If code changes, this page does not update itself: see [How to check it again](#how-to-check-it-again).

## The three levels in one picture

```mermaid
flowchart TD
  P["Person (brain page 8765)"] --> O[orchestrator]
  O -->|delegates| H[hands]
  O -->|delegates| E[eyes]
  O -->|delegates| R[reactor agent]
  H -->|"4 job tools"| T["TOP LEVEL: jobs (L5)<br/>exfoliate_chips, search_chip, revisit_chip,<br/>place_chip_on_transfer_stage, stack_device"]
  E -->|"inspect_bench"| T
  O -->|"save_project_status (done)"| T2["cool_experiment_stages<br/>(via complete_experiment)"]
  H -->|"run_molecule (one at a time)"| M["MOLECULES (L4)<br/>28 on the real lab, 18 in the sim"]
  T -->|"each job is a fixed sequence of"| M
  M -->|"each molecule is v1's sequence of"| A["ATOMS: single device commands (L1-L2)<br/>go_to_point, heat, arm_suction, set_switch, capture, focus_by, ..."]
  DBG["Person at the lab PC:<br/>debug page 8780, probe, bench tests"] --> A
  DBG --> M
  A --> D["drivers: G-code, relays, PSU, KZ-100, Kinesis, TMCL, cameras"]
  R -->|"reactor's own Lab Console words"| RX["vdW reactor recipes<br/>(not jobs / molecules / atoms of ours)"]
```

Short answer to "what can the agent see and call":

| Level | How many (real lab / sim) | Agent can SEE it | Agent can CALL it |
| --- | --- | --- | --- |
| Top level (jobs, L5) | 7 names / 9 names | yes, each one is a tool or behind a tool | yes: hands (5 jobs through 4 tools; 6 in the sim), eyes (`inspect_bench`), orchestrator (cooling at the end) |
| Molecules (L4) | 28 / 18 | yes: `list_molecules` (hands, orchestrator) | only hands, one at a time, through `run_molecule` |
| Atoms (L1-L2 device commands) | 25 exfoliation + 23 stacking / 8 per module | no | no: no brain tool sends them; only people at the lab PC (debug page 8780, probe, bench tests) and the molecules themselves |

In v1, the processing agent had every level as its own tool: 4 assemblies + checkpoint resume, 19 molecules and
71 atoms (`v1/agents/processing_agent/workflows/__init__.py create_all_workflow_tools`). Now the agent asks for whole
named jobs, may run one molecule when asked, and never sends a single device command (raw motion, a relay, a
heater). Safety limits, leases and stop live in the station (SafetyGate), not in the agent.

Level names. "L1-L6" in qumus-lab are its bring-up levels: L1 read only, L2 one actuator at a time, L3 bench
measurements (not an action level), L4 molecules (`qumus_lab/ops`), L5 jobs (`qumus_lab/flows`), L6 the scripted
Hall bar without AI (`qumus_lab/hallbar_script.py`). In this page "atom" = an L1-L2 device command, "molecule" =
L4, "top level" = L5 job (v1 called it an assembly).

## 1. Top level: jobs (L5)

A job answers at once with a `run_id`; its steps go into the station's records, which the brain mirrors.

| Job | Station module | v1 equivalent | Molecules it runs, in order (qumus-lab) | Real lab | Sim | Brain tool that sends it (agent) |
| --- | --- | --- | --- | --- | --- | --- |
| `exfoliate_chips` | exfoliation | `assembly_exfoliation` | `prepare_mother_tape` when the tape needs it, then `exfoliate_chip` per chip | yes | yes | `exfoliate_chips` (hands) |
| `place_chip_on_transfer_stage` | stacking | part of `assembly_device` | `place_chip_on_stage` | yes | yes | `place_chip_on_transfer_stage` (hands) |
| `search_chip` | stacking | `search_chip_assembly` | `place_chip_on_stage`, `scan_chip`, `revisit_flake` per candidate, `store_chip` | yes | yes | `search_chip` (hands) |
| `revisit_chip` | stacking | part of `search_chip_assembly` | `place_chip_on_stage`, `revisit_flake` per flake, `store_chip` | yes | yes | `search_chip` with `revisit_only=true` (hands) |
| `stack_device` | stacking | `assembly_device` / `assembly_quantum_hall_device` | `set_initial_temp`, `load_stamp`, `remove_stamp`; per flake: `place_chip_on_stage`, `go_to_flake`, `initialize_stamp`, `adjust_touching_point` (first flake), `pick_up`, `remove_stamp`, `check_pickup`, `store_chip`; target: `place_chip_on_stage`, `go_to_target`, `initialize_stamp`, `drop_down`, `remove_stamp`, `record_device`, `store_chip`, `recycle_stamp` | yes | yes | `stack_device` (hands) |
| `cool_experiment_stages` | both (sim: stacking) | none (new) | heaters off, wait below 40 C (no arm motion) | yes | yes | not a tool: `save_project_status` with done (orchestrator) asks the station's `complete_experiment`, which queues it |
| `inspect_bench` | both (sim: stacking) | lab manager desk scan | desk camera photos (+ v1 desk detection with qumus-eyes) | yes | yes | `inspect_bench` (eyes) |
| `prepare_material_metal` | stacking | none (reactor preparation) | sim stacking steps | no | yes | `stack_device` (hands) when the project has a material-metal reactor requirement |
| `prepare_reactor_pair` | stacking | none | sim stacking steps | no | yes | none today (older reactor flow) |

The sim lab also registers reactor jobs on its reactor module (`load_reactor_chip`, `reactor_material_metal`, ...).
The brain does not use them: it drives the reactor through the reactor's Lab Console (section 5).

## 2. Molecules (L4)

A molecule is one v1-level sequence: same G-code lines, order and numbers as v1 (qumus-lab, since 2026-12-14). Each
station marks it with a describe summary starting "L4". The brain lists exactly those (not jobs, not local-only):
`qumus2/stations/catalog.py is_molecule`. Hands can run one with `run_molecule`; it is not a job (no automatic checks,
corrections or recovery tools). The real lab also refuses any molecule whose points are not bench-measured, unless
`dev_mode` is on.

### Exfoliation module (left arm, tape, exfoliation stage)

| Molecule | What it does | v1 name | v1 level | Sim |
| --- | --- | --- | --- | --- |
| `arm_home` | Left arm to home X0 Y220 Z95 | `AtomLeftArmHome` (`home_to_exfoliation_stage`) | atom | yes |
| `load_chip` | Chip from a board place onto the exfoliation stage | `AtomLeftArmPlaceSiliconChip` | atom | yes |
| `load_carrier` | Crystal carrier (glass slide) onto the stage | `AtomLeftArmPlaceRawCarrier` | atom | yes |
| `unload_chip` | Chip from the stage to a board place | `AtomLeftArmStoreSiliconChip` | atom | yes |
| `unload_carrier` | Carrier back to its place | `AtomLeftArmStoreRawCarrier` | atom | yes |
| `massage` | Press the tape onto the stage (v1 strokes) | `AtomLeftArmMassage` | atom | yes |
| `exfoliate_on_stage` | Tape on, massage, heat cycle, cool below 60 C, peel | middle part of `molecule_exfoliate_chip` | part of a molecule | yes |
| `prepare_mother_tape` | Crystal from a carrier onto the tape | `molecule_prepare_mother_tape` | molecule | yes |
| `exfoliate_chip` | Chip on stage, exfoliate, store, new tape | `molecule_exfoliate_chip` | molecule | yes |
| `clear_exfoliation_stage` | Whatever is on the stage to a free place, park | `molecule_clear_stage` | molecule | yes |

### Stacking module (right arm, microscope, stamp, transfer stage)

| Molecule | What it does | v1 name | v1 level | Sim |
| --- | --- | --- | --- | --- |
| `arm_home` | Right arm to home X0 Y260 Z140 | `AtomRightArmHome` (`home_to_search_stage`) | atom | yes |
| `place_chip_on_stage` | Chip from a board place onto the transfer stage, vacuum on, stage to microscope | `molecule_pickup_chip_to_transfer_stage` | molecule | yes |
| `store_chip` | Chip from the transfer stage back to a board place | `molecule_store_search_silicon_chip` | molecule | yes |
| `load_stamp` | Stamp from the right board onto the stamp holder | `molecule_load_stamp` | molecule | yes |
| `initialize_stamp` | Stamp over the stage (L 120, z 5.4), focus +25 mm, autofocus | `molecule_initialize_stamp` | molecule | no |
| `remove_stamp` | Stamp up (z 6.5) and away (L 160), focus -25 mm | `molecule_remove_stamp` | molecule | yes |
| `recycle_stamp` | Used stamp into the bin | `molecule_recycle_stamp` | molecule | yes |
| `set_initial_temp` | Transfer stage to 90 C | `molecule_set_initial_temp` | molecule | yes |
| `transfer_heat_off` | Transfer heater off | `AtomHeaterOff` + `AtomTransferHeaterRelayOff` | atoms | yes |
| `adjust_touching_point` | Find the first stamp contact (Newton rings) | `molecule_adjust_touching_point` | molecule | no |
| `pick_up` | Lower until the contact front covers the flake, lift | `molecule_pick_up` | molecule | no |
| `drop_down` | Heat to 155 C, stamp to z 4.9, wait > 170 C, lift 5 mm, heater off | `molecule_drop_down` | molecule | no |
| `scan_chip` | Tile the chip, flakes into the ledger | `molecule_corner_detection` + `molecule_autosearch` | 2 molecules | no |
| `revisit_flake` | Re-find one flake at 20x, refine its position | `molecule_flake_refind_rough` + `_accurate` | 2 molecules | no |
| `go_to_flake` | Put a recorded flake on the 5x pick-up target | refind + positioning inside `assembly_device` | inside an assembly | no |
| `go_to_target` | Put the drop point (mm from chip centre) on the 5x target | positioning inside `assembly_device` | inside an assembly | no |
| `check_pickup` | With the stamp away: is the flake gone? | none (new) | new | no |
| `record_device` | Photos at 5x, 10x, 20x, 100x | `molecule_record_device` | molecule | no |

v1 molecule not offered anywhere: `molecule_reset_system` (home everything). v1 `resume_processing_checkpoint` is
replaced by the job controls in section 4.

## 3. Atoms: single device commands (L1-L2)

These are station commands that are neither molecules nor jobs. "Local only" = refused unless sent from the lab
PC itself (debug page 8780, probe, bench tests); a remote client such as the brain gets a refusal. "Lease" = the
sender must hold the module's lease. The brain has **no tool** that sends any of them, local only or not.

| Command | Module | What it does | Local only | v1 atoms it replaces | Sim |
| --- | --- | --- | --- | --- | --- |
| `read_all`, `read` | both | Query every device / one device, no motion | no (any client) | `AtomReadTemperature`, `AtomSampleStageGetPosition`, `AtomTransferGetPositions` | `read_all` |
| `home_query` | both | Which devices know their position (never homes) | no (any client) | none | yes |
| `capture` | both | One picture from a camera | no (any client) | `AtomCameraSnap`, `AtomCameraTakePhoto` | yes |
| `go_to_point` | both | Move a device to a named point from `points.yaml` | no (lease) | `AtomLeftArmMoveTo`, `AtomRightArmMoveTo`, `AtomSampleStageMoveTo/MoveHome/MoveToMicroscope` | yes |
| `jog` | both | Small relative move (0.5 / 0.1 / 0.05 mm caps) | yes | `AtomSampleStageMoveRelative`, `AtomTransferJogAxis` | yes |
| `move_axis` | both | One axis to a typed position | yes | `AtomTransferMoveAxisTo/By`, stage moves | no |
| `move_xyz` | both | Arm to one typed XYZ (one straight move) | yes | `AtomLeftArmMoveTo`, `AtomRightArmMoveTo` | no |
| `arm_suction` | both | Nozzle suction on/off | no (lease) | `AtomLeftArmVacuumOn/Off`, `AtomRightArmVacuumOn/Off` | no |
| `rotate_nozzle` | both | Turn the arm nozzle | no (lease) | `AtomLeftArmRotateNose` | no |
| `set_switch` | both | Relay on/off with auto-off <= 10 s (vacuums, fan) | yes | `AtomVacuumOn/Off`, `AtomTransferStageVacuumOn/Off`, `AtomTransferArmVacuumOn/Off`, `AtomExfoliationFanOn/Off`, heater relays | yes |
| `heat` | both | Heat with a mandatory timeout | no (lease) | `AtomHeaterOn/Set`, `AtomWaitUntilReachTemperature` | yes |
| `heat_off` | both | Heater and relay off (any client, also when locked) | no (any client) | `AtomHeaterOff`, heater relay off | yes |
| `known_state` | both | Unknown on/off devices to their safe state | yes | none | no |
| `zone_acquire`, `zone_release` | both | Take / give back the shared middle board | no (lease) | none (new safety) | no |
| `zone_clear` | both | A person confirms no arm is in the zone | yes | none | no |
| `arm_diagnostics` | both | Read arm tool module and firmware | yes | none | no |
| `reconnect_arm` | both | Reopen an arm port after a person confirms | yes | none | no |
| `arm_v1_plan` | both | List v1's lines of an arm action, no motion | no (any client) | none (bench test) | no |
| `arm_v1_step` | both | Send one step of a v1 arm action | yes | none (bench test) | no |
| `apply_tape`, `peel_tape` | exfoliation | Lay / peel the tape with v1's arc | no (lease) | `AtomTapeApply`, `AtomTapePeel` | no |
| `advance_tape` | exfoliation | Feed new tape | no (lease) | `AtomTapeRelease`, `AtomTapeAdjust` | no |
| `gantry_power` | exfoliation | Gantry steppers on/off | no (lease) | `AtomExfoliatorPowerOn/Off` | no |
| `set_objective` | stacking | Turret to an objective | no (lease) | `AtomTurretRotate` | no |
| `focus_by` | stacking | Relative focus move in um | no (lease) | `AtomFocusMoveRelative` | no |

v1 atoms with no command of their own (used only inside the molecules, or not needed): camera live view,
autofocus, auto exposure and AF zone (`AtomCamera*`), `AtomFocusSetZero`, `AtomSampleStageSet*`,
`AtomTransferConnect/Disconnect/HomeAll/HomeAxis/Set*Speed/StopPDV`, `AtomExfoliatorHome`, `AtomWait`,
`AtomWaitUntilDropTemperature`, observer start/stop.

## 4. Job controls (not actions, but the agent uses them)

| Command | What it does | Real lab | Sim | Brain side |
| --- | --- | --- | --- | --- |
| `job_status` | One job's run row and steps | yes | yes | `get_job_status`, `wait_job` (+ the record feed) |
| `job_cancel` | Stop one job or drop it from the queue | yes | yes | page Stop / stop of a running job |
| `put_records` | Brain -> lab: project, samples, reservations | yes | yes | sent before every job command |
| `job_retry` | Run again from the failed step | **no** | yes | `retry_job` (hands) |
| `job_reverify` | Re-check the failed step, no motion | **no** | yes | `reverify_job` (hands) |
| `job_resume`, `job_resume_all` | Continue after a stop | **no** | yes | page Continue |
| `job_review_waiting` | A person's answer to a step waiting for review | **no** | yes | page |
| `complete_experiment` | End of experiment: queues `cool_experiment_stages` | **no** | yes | `save_project_status` done (orchestrator) |

`replace_chip` (hands) submits the same job again with another chip, so it works on both. `skip_chip` only changes
the brain's sample ledger.

## 5. vdW reactor (its own vocabulary)

The reactor is not split into our jobs / molecules / atoms. The brain speaks the reactor's own Lab Console words
(`qumus2/reactor/`, `adapter: console` in stations.yaml). The reactor's devices (robot, stage, furnace, microscope,
vision, thermal) belong to the reactor owner's services.

| Brain tool | Agents | What it asks the reactor for |
| --- | --- | --- |
| `reactor_status` | reactor, orchestrator | Read console, furnace, stage, microscope, robot (no action) |
| `reactor_stop` | reactor, orchestrator | Stop everything, heat and gas off |
| `reactor_handover_in`, `reactor_handover_out` | reactor | A person puts / takes the chip in / out of a tray slot |
| `reactor_load`, `reactor_unload` | reactor | Recipes `crucible-load`, `crucible-unload` |
| `reactor_heat` | reactor | A furnace temperature program with optional gas |
| `reactor_snapshot`, `reactor_record` | reactor | One microscope picture / recipe `microscope-record` |

## 6. What each agent sees and can call

"Lab" = sends something to a station (or reads from one). Every other tool only reads or writes the brain's own
records. Every tool call first passes the brain's policy check (`qumus2/agents/policy.py`): the agent must be allowed
the tool, the arguments must validate, the referenced samples must exist, and named rules must pass, for example
`exfoliate_chips` needs the advisor's experience look-up and reviewed earlier runs, `stack_device` needs the accepted
selection and design, recovery tools have a budget. The orchestrator also has to make a plan first, let the eyes
look before the hands are sent, and let the advisor look up the material before an exfoliation.

| Agent | Lab actions it can call | Lab things it can only see | No lab access |
| --- | --- | --- | --- |
| orchestrator | `save_project_status` done (-> cooling), `reactor_stop` | `list_molecules`, `wait_job`, `get_job_status`, `reactor_status`, `get_instrument_status` (stored readings) | delegates all other lab work |
| hands | `exfoliate_chips`, `search_chip` (+ revisit), `place_chip_on_transfer_stage`, `stack_device`, `run_molecule`, `retry_job`, `reverify_job`, `replace_chip` | `list_molecules`, `wait_job`, `get_job_status`, `get_lab_setup` | |
| eyes | `inspect_bench` (photos only, moves nothing) | `get_job_status`, `get_instrument_status` | |
| reactor | the 8 reactor tools | `wait_job`, `get_job_status`, `get_lab_setup` | |
| advisor | none | `get_instrument_status` | records only |
| picker | none | none | images and records only |
| designer | none | none | layout and records only |

Full list of the 56 brain tools (each agent sees only its own; the orchestrator's delegation tool comes from the SDK):

| Tool | Agents | Kind | What it does |
| --- | --- | --- | --- |
| `exclude_flake` | orchestrator | state | Record that the user vetoed a flake; it can no longer be selected or used |
| `get_device_plan` | orchestrator, advisor, designer | query | The Device Guidance accepted so far (or none), with any requirement changes the designer assessed |
| `get_experience` | orchestrator, advisor, picker, designer | query | What the lab knows before an experiment: experience entries (confirmed, on trial; sources and ... |
| `get_flake_candidates` | orchestrator, picker, designer | query | The device plan's flake roles (material, count, thickness, minimum area) and the candidate ... |
| `get_instrument_status` | orchestrator, advisor, eyes | query | Read the latest stored device observations, with event time and age |
| `get_job_status` | orchestrator, eyes, hands, reactor | job | Current status of a job (full=true: every step's expected values, measurements and observations) |
| `get_lab_setup` | orchestrator, advisor, hands, reactor | query | Registered experimental capabilities and prerequisites, not inventory or current instrument ... |
| `get_project_context` | orchestrator | query | Current project state, Task Plan and plan_version for editing |
| `get_target_geometry` | orchestrator, advisor, designer | query | Read a target chip's electrode design or calibrated dimensions before setting flake area/shape ... |
| `list_molecules` | orchestrator, hands | query | List the single molecule-level actions (v1 molecules, the steps whole jobs are made of: ... |
| `list_samples` | orchestrator, advisor, eyes, hands, picker, designer, reactor | query | List samples (chips, flakes, carriers, tape) with where they are and their status and material ... |
| `query_run_records` | orchestrator | query | Audit query: per-parameter run aggregates and flake yield |
| `reactor_status` | orchestrator, reactor | query | Read the vdW reactor: console, control holders, furnace (temperature, target, mode, gas %, ... |
| `reactor_stop` | orchestrator, reactor | hardware | Stop the reactor now: console motion stop (also holds a recipe run), stop of robot, stage and ... |
| `record_material_source` | orchestrator | state | Record a person's material-tape identity or replacement in storage, citing their message |
| `record_outcome` | orchestrator | state | Record a result a person reports later, outside the system (a device measured, a flake that broke) |
| `record_project_artifact` | orchestrator | state | Register or update a project artifact |
| `record_stamp_support` | orchestrator | state | Record the person's known stamp contact film (PC or mica) without inferring it from images |
| `refine_plan` | orchestrator | state | Refine existing steps by stable ID, insert newly numbered steps before/after existing IDs and ... |
| `register_target_geometry` | orchestrator | state | Register explicit target design/calibration data from a person's JSON message ... |
| `report_new_film` | orchestrator | state | A person reports replacing PC or mica contact support on a used/torn stamp: record the explicit ... |
| `request_human_help` | orchestrator, hands, reactor | notify | Ask a human for help (L2) |
| `retire_experience` | orchestrator | state | A person says an experience is wrong: retire it (kept with the reason) |
| `save_project_status` | orchestrator | state | Save a short project status summary |
| `teach_experience` | orchestrator | state | Record what a person told you about the lab ("this crystal is too thick", "use 70 C for hBN") as ... |
| `update_plan` | orchestrator | state | Replace Qumus's Task Plan (delegation order, not Device Guidance or Layout) |
| `wait_job` | orchestrator, hands, reactor | job | Wait up to timeout_s for a job; returns progress if not done |
| `propose_experience` | advisor | state | Write a new experience from reviewed real runs |
| `review_runs` | advisor | query | After experiments: the facts of every finished, not yet reviewed real-lab run (recipe, purpose, ... |
| `submit_device_plan` | advisor | state | Submit Advisor Device Guidance (layer stack, contacts, gate, channel) the team will build |
| `vote_experience` | advisor | state | Record that one finished real run supports or contradicts an experience |
| `inspect_bench` | eyes | query | Look at the bench with the overview camera and report what is where (detections per region, with ... |
| `exfoliate_chips` | hands | hardware | Exfoliate a crystal onto bare chips (v1 assembly_exfoliation) |
| `place_chip_on_transfer_stage` | hands | hardware | Move a chip FROM its storage slot TO the transfer stage; this cannot store or unload a chip |
| `replace_chip` | hands | recovery | Use another chip: run the failed job's flow again with new_chip_id instead of its chip |
| `retry_job` | hands | recovery | Re-place / re-do: run the job again from the step that failed (its own checks and corrections ... |
| `reverify_job` | hands | recovery | Re-shoot: run the failed step's check again without moving anything |
| `run_molecule` | hands | hardware | Run ONE molecule-level action on a lab station (see list_molecules) and wait until it ends; a ... |
| `search_chip` | hands | hardware | Search an exfoliated chip under the microscope (v1 search_chip_assembly): 10X scan, then the ... |
| `skip_chip` | hands | recovery | Mark a chip as unusable for this project |
| `stack_device` | hands | hardware | Transfer the accepted top-first stack onto its observed target (electrodes or predeposited metal) |
| `report_selection_blocked` | picker | state | Report that a role cannot be filled: too few good flakes (exfoliate_and_search_one_chip) or ... |
| `submit_flake_selection` | picker | state | Submit the complete flake set for the device |
| `view_flake_images` | picker, designer | query | Show the captured 100X and 20X optical images, original label mask and separate ... |
| `assess_relaxation` | designer | state | Judge whether a looser requirement for one flake role still gives a working device that fits the ... |
| `create_device_design` | designer | state | Create a real editable KLayout GDS for the eight-contact wafer and selected hBN/Gr |
| `get_design_context` | designer | query | The device plan, the selected flakes by role with their size, thickness and image paths, and any ... |
| `report_design_infeasible` | designer | state | The selected flakes cannot hold the device after bounded placement attempts: hand the ... |
| `submit_design` | designer | state | Submit the device layout for the selected flakes |
| `reactor_handover_in` | reactor | hardware | A person puts the chip into a reactor tray slot (chips are handed over by hand for now) |
| `reactor_handover_out` | reactor | hardware | A person takes the chip out of a reactor tray slot |
| `reactor_heat` | reactor | hardware | Run a temperature program on the chip in the crucible: steps of target temperature, ramp rate ... |
| `reactor_load` | reactor | hardware | Load the chip from its tray slot into the furnace crucible (reactor recipe crucible-load: robot ... |
| `reactor_record` | reactor | hardware | Record the microscope for some seconds (reactor recipe microscope-record) |
| `reactor_snapshot` | reactor | hardware | Take one microscope picture through the furnace window and return it |
| `reactor_unload` | reactor | hardware | Take the chip out of the crucible back into an empty tray slot (reactor recipe crucible-unload) |

## 7. Known gaps and mismatches (2026-12-17)

1. **"L4" mixes v1 levels.** Eight qumus-lab L4 commands are v1 atoms (`arm_home` x2, `load_chip`, `load_carrier`,
   `unload_chip`, `unload_carrier`, `massage`, `transfer_heat_off`), one is half a v1 molecule
   (`exfoliate_on_stage`), two merge two v1 molecules each (`scan_chip`, `revisit_flake`), three are steps that
   lived inside v1's `assembly_device` (`go_to_flake`, `go_to_target`) or are new (`check_pickup`). The agent sees
   them all as "molecules". Renaming or regrouping changes the station interface and needs Jialei's decision.
2. **Sim is missing 10 stacking molecules** (the stamp process and the microscope search). The sim keeps that
   state inside one `stack_device` run.
3. **The real lab has no job recovery controls.** `retry_job`, `reverify_job`, Continue after Stop and the end of
   experiment cooling through `save_project_status` work in the sim only; on the real lab they are refused.
4. **The agent cannot send any atom.** This is on purpose (v1 let it), but it means a single relay, vacuum, heater
   or focus step outside a molecule needs a person at the lab PC.
5. v1's `molecule_reset_system` is not offered; `prepare_material_metal` / `prepare_reactor_pair` exist in the sim
   only.

## How to check it again

- Stations: each module's `GET /api/describe` (contract v1) or contract 2 describe lists every command with
  `job`, `local_only`, `motion`, and the summary; "L4" at the start marks a molecule.
- Brain: `qumus2.agents.tooling.DEFAULT_REGISTRY` after `import qumus2.agents.tools`; `for_agent(name)` is exactly
  the list an agent's model sees. `list_molecules` from the brain shows what hands could run right now.
