---
title: PLEXOS to Sienna Property Mappings
---

This page documents the property-level mappings used by
`r2x-plexos-to-sienna`. The class mappings are summarized in
[PLEXOS to Sienna](/R2X/how-to/plexos-to-sienna/). This page explains how fields are
copied or computed after the target class is selected.

The authoritative source is the
[`rules.json`](https://github.com/NatLabRockies/R2X/blob/main/packages/r2x-plexos-to-sienna/src/r2x_plexos_to_sienna/config/rules.json)
file. In the tables below, **field map** means a direct source-to-target field
copy and **getter** means a computed value supplied by a translation helper.

## Component conversion

PLEXOS generator categories are resolved by `get_gen_technology_class`; matching
rules select the Sienna class. The selected rule combines direct identity fields,
defaults and computed properties. The groups below summarize the target families,
not an unconditional expansion of one generator into every displayed class.

### Generator family selection

```mermaid
flowchart LR
  accTitle: PLEXOS generator family selection
  accDescr: PLEXOSGenerator is classified by get_gen_technology_class. Thermal, hydro, renewable or condenser matching rules select the corresponding Sienna class. Tables specify the properties for each target.
  G["PLEXOSGenerator"] --> C{"get_gen_technology_class"}
  C -->|"thermal / thermal-multi-start"| T["ThermalStandard<br/>ThermalMultiStart"]
  C -->|"hydro-dispatch / hydro-turbine"| H["HydroDispatch<br/>HydroTurbine"]
  C -->|"renewable-dispatch / renewable-non-dispatch"| R["RenewableDispatch<br/>RenewableNonDispatch"]
  C -->|"synchronous-condenser"| S["SynchronousCondenser"]
  class G source
  class C process
  class T,H,R,S target
  classDef source fill:#d9effa,stroke:#0079c2,color:#003a69,stroke-width:2px
  classDef process fill:#f4f7f9,stroke:#7890a0,color:#293d4d
  classDef target fill:#003a69,stroke:#0079c2,color:#ffffff,stroke-width:2px
```

Within each grouped node, the class matches the corresponding classification
value in the same order. Generator limits, costs, bus references and services
come from getters; they are not all direct field copies.

### Loads and bus references

`PLEXOSRegion` and `PLEXOSPurchaser` have separate rules that produce `PowerLoad`.
Their getters resolve target bus references through source memberships and
compute load properties. Node load time series are attached to target loads
under the `active_power` name by the translation helpers.

```mermaid
flowchart LR
  accTitle: PLEXOS load property conversion
  accDescr: Separate PLEXOSRegion and PLEXOSPurchaser rules map identity fields and compute bus and power properties for PowerLoad. Memberships resolve bus references; helpers attach renamed active_power time series.
  R["PLEXOSRegion"] --> M["Map identity<br/>Resolve memberships<br/>Compute load properties"]
  P["PLEXOSPurchaser"] --> M
  M --> L["PowerLoad<br/>bus, active_power<br/>max_active_power + base_power"]
  class R,P source
  class M process
  class L target
  classDef source fill:#d9effa,stroke:#0079c2,color:#003a69,stroke-width:2px
  classDef process fill:#f4f7f9,stroke:#7890a0,color:#293d4d
  classDef target fill:#003a69,stroke:#0079c2,color:#ffffff,stroke-width:2px
```

## Common Fields

| Source property | Target property | Mapping |
| --- | --- | --- |
| `name` | `name` | field map |
| `uuid` | `uuid` | field map |
| `category` | `category` | field map or target default |
| PLEXOS `availability`/`units` | `available` or `units` | getter or field map |

## Network and Loads

| Source class | Target class | Direct fields | Computed properties |
| --- | --- | --- | --- |
| `PLEXOSZone` | `LoadZone` | `name`, `category`, `uuid` | `peak_active_power`, `peak_reactive_power` |
| `PLEXOSNode` | `ACBus` | `name`, `available` (`units`), `category` | `number`, `base_voltage`, `magnitude`, `bustype`, `area`, `load_zone`, `angle`, `ext` |
| `PLEXOSRegion` | `PowerLoad` | `name`, `uuid`, `category` | `bus`, `active_power`, `reactive_power`, `max_active_power`, `max_reactive_power`, `base_power` |
| `PLEXOSPurchaser` | `PowerLoad` | `name`, `uuid`, `category` | `bus`, `active_power`, `available`, `max_active_power`, `reactive_power`, `max_reactive_power`, `base_power` |
| `PLEXOSRegion` | `Area` | `name`, `category` | `load_response`, `peak_active_power`, `peak_reactive_power` |

Node-to-region and purchaser-to-node memberships are used by the getters to
resolve the target bus. A node's `load` time series is renamed to the target
load's `active_power` time series. Node `voltage` supplies bus `base_voltage`
in kV; missing or invalid values leave it unset with a warning. Bus `magnitude`
comes from the per-unit `ac_voltage_magnitude`, which defaults to 1; negative
or non-finite magnitudes are left unset with a warning.

An explicit Node `Is Slack Bus` flag (`-1`, or legacy `1`) maps to Sienna
`REF`; other nodes map to `PQ`. A regional `Reference Node` membership is
not treated as an electrical reference. Translation warns if an in-service
AC island has no `REF` or has multiple `REF` buses, without changing them.
Older XML exports without explicit slack flags cannot recover the original
electrical references from regional memberships; regenerate the XML from
the source system or supply the correct flags.

## Generator Properties

| Selected Sienna class | Direct fields | Computed properties |
| --- | --- | --- |
| `ThermalStandard` | `name`, `uuid`, `category`, `rating` | `active_power`, `active_power_limits`, `available`, `base_power`, `bus`, `fuel`, `must_run`, `operation_cost`, `prime_mover_type`, `ramp_limits`, `reactive_power`, `reactive_power_limits`, `services`, `status`, `time_at_status`, `time_limits` |
| `ThermalMultiStart` | `name`, `uuid`, `category`, `rating` | Thermal properties plus `start_types` |
| `HydroDispatch` | `name`, `uuid`, `category`, `rating` | `active_power`, `active_power_limits`, `available`, `base_power`, `bus`, `operation_cost`, `prime_mover_type`, `ramp_limits`, `reactive_power`, `reactive_power_limits`, `services`, `status`, `time_at_status`, `time_limits` |
| `HydroTurbine` | `name`, `uuid`, `category`, `rating` | `active_power`, `active_power_limits`, `available`, `base_power`, `bus`, `operation_cost`, `prime_mover_type`, `ramp_limits`, `reactive_power`, `reactive_power_limits`, `services`, `time_limits` |
| `HydroPumpTurbine` | `name`, `uuid`, `category` | Turbine properties plus pump limits and efficiency |
| `RenewableDispatch` | `name`, `uuid`, `category`, `rating` | `active_power`, `available`, `base_power`, `bus`, `operation_cost`, `power_factor`, `prime_mover_type`, `reactive_power`, `reactive_power_limits`, `services` |
| `RenewableNonDispatch` | `name`, `uuid`, `category`, `rating` | `active_power`, `available`, `base_power`, `bus`, `power_factor`, `prime_mover_type`, `reactive_power`, `services` |
| `SynchronousCondenser` | `name`, `uuid`, `category`, `rating` | `active_power_losses`, `available`, `base_power`, `bus`, `reactive_power`, `reactive_power_limits`, `services` |

Generator `category` selects the row family; see the category diagram and
family details in [PLEXOS to Sienna](/R2X/how-to/plexos-to-sienna/).
Generator `available` is true when its PLEXOS `units` count is greater than
zero and false when it is zero, regardless of connected-bus availability.
For thermal generators, `must_run` is true when the greater of `Must-Run Units`
and `Commit` is positive. `Commit = -1` means commitment is optimized and
does not itself require a unit to run. A positive requirement smaller than
`Units` cannot be represented by Sienna's whole-generator boolean and raises
an error.

For hydro generators, PLEXOS `VO&M Charge` becomes the Sienna variable O&M
cost, with no additional fuel cost. If a VO&M time series is present, the
translator warns that the cost uses the fixed scalar value instead; the parser
normally sets that scalar to the profile maximum. Pumped-hydro round-trip
efficiency is split equally between pump and turbine: each receives the square
root of the PLEXOS efficiency fraction. HydroPowerSimulations applies the mapped pumped-hydro
operating cost to both generation and pumping; the translator warns when a
nonzero VO&M charge is mapped because this can differ from PLEXOS.

For `HydroDispatch`, PLEXOS daily, weekly, monthly and yearly energy limits
in GWh are distributed evenly across the represented hours and attached as
an hourly `hydro_budget` profile. The normalized values have the
`get_max_active_power` multiplier for PowerSystems retrieval. The original
hourly profile cannot be recovered from an aggregated limit. Consumers must
enforce the intended energy-budget periods and account for previously used
energy when operating on partial or rolling periods; the hourly values alone
do not establish those constraints. Partial periods are allocated their
full input budget across the hours represented in the imported horizon.

## Other Components

| Source class | Target class | Property highlights |
| --- | --- | --- |
| `PLEXOSReserve` | `VariableReserve` | `time_frame`, `requirement`, `reserve_type`, `direction`, `sustained_time`, `participation`, `deployment` fractions |
| `PLEXOSLine` | `Line` / `MonitoredLine` / `TwoTerminalGenericHVDCLine` | `active_power_flow`, `available`, `ratings`, `resistance`, `reactance`, `arcs`, `flow_limits`, `losses` |
| `PLEXOSTransformer` | `Transformer2W` / `TapTransformer` / `PhaseShiftingTransformer` | `available`, `resistance`, `reactance`, `rating`, `tap`, `control_objective`, `shunt`, `winding_group` |
| `PLEXOSInterface` | `TransmissionInterface` | `flow_limits`, `availability`, `direction` mapping |
| `PLEXOSBattery` | `EnergyReservoirStorage` | `power_limits`, `efficiency`, `SOC`, `storage` capacity/target, `technology`, `bus`, `services` |
| `PLEXOSStorage` | `HydroReservoir` | `initial_level`, `storage_level_limits`, `operation_cost`, `services` |

Line, transformer, battery and load availability is also constrained
by their connected buses. If an otherwise available device is connected to an
unavailable bus, translation marks it unavailable and logs a warning identifying
the device and bus. This applies to the values resolved by the PLEXOS parser for
the selected model and scenarios; it does not validate every possible scenario
or time-varying Units profile.

PLEXOS line resistance is series resistance, not shunt conductance. Because the
PLEXOS line model does not provide per-end shunt conductance, translated lines
use zero for both ends and translation warns once. Nonzero source shunts cannot
be reconstructed from the XML.

Energy-type reservoirs use PLEXOS `Initial Volume / Max Volume` as their
initial-level fraction, while storage limits are converted from GWh to MWh.
Zero initial and maximum volume maps to zero; an initial volume greater than
the maximum is rejected.

Target defaults such as `category="power-load"`, `category="node"`, and
`category="line"` are applied by the rules when the source does not provide a
compatible value. Category filters distinguish monitored lines, HVDC lines,
and transformer variants.
