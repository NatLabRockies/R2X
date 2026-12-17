---
title: Sienna to PLEXOS Property Mappings
---

This page documents property-level mappings for `r2x-sienna-to-plexos`. The
class-level flow is shown in [Sienna to PLEXOS](/R2X/how-to/sienna-to-plexos/). The
[authoritative rules](https://github.com/NatLabRockies/R2X/blob/main/packages/r2x-sienna-to-plexos/src/r2x_sienna_to_plexos/config/rules.json)
contain the complete field maps, getters, defaults, and filters.

## Component conversion

Sienna's operating classes converge on a smaller set of PLEXOS classes.
The diagrams summarize generator convergence and two network mappings. Each
source family retains its own getters and defaults; sharing a target class does
not make all property mappings identical.

### Generator family convergence

Thermal, hydro and renewable classes listed in the table create
`PLEXOSGenerator`. Identity fields are mapped, while source-family getters
compute operating properties and defaults assign the target category.

```mermaid
flowchart LR
  accTitle: Sienna generator families converge on PLEXOSGenerator
  accDescr: ThermalStandard and ThermalMultiStart, four listed hydro generator classes, and RenewableDispatch and RenewableNonDispatch use family-specific maps and getters to create PLEXOSGenerator.
  T["ThermalStandard<br/>ThermalMultiStart"] --> C["Map identity<br/>Assign category<br/>Compute family-specific properties"]
  H["HydroDispatch / HydroEnergyReservoir<br/>HydroTurbine / HydroPumpTurbine"] --> C
  R["RenewableDispatch<br/>RenewableNonDispatch"] --> C
  C --> G["PLEXOSGenerator<br/>capacity + operating properties"]
  class T,H,R source
  class C process
  class G target
  classDef source fill:#d9effa,stroke:#0079c2,color:#003a69,stroke-width:2px
  classDef process fill:#f4f7f9,stroke:#7890a0,color:#293d4d
  classDef target fill:#003a69,stroke:#0079c2,color:#ffffff,stroke-width:2px
```

### Network properties and relationships

`ACBus` becomes a `PLEXOSNode`, with voltage and slack-related properties computed
from the bus. `Area` becomes a `PLEXOSRegion`, with load computed by getters.
After rule application, membership helpers connect these objects into the PLEXOS
network; those relationships are not represented by scalar field maps alone.

```mermaid
flowchart LR
  accTitle: Sienna bus and area property conversion
  accDescr: ACBus identity maps plus voltage and slack getters create PLEXOSNode. Area identity maps plus load getters create PLEXOSRegion. Membership helpers connect target network objects after rule application.
  B["ACBus"] --> V["Map name + uuid<br/>Compute voltage + slack"]
  V --> N["PLEXOSNode"]
  A["Area"] --> L["Map identity<br/>Compute load + units"]
  L --> R["PLEXOSRegion"]
  class B,A source
  class V,L process
  class N,R target
  classDef source fill:#d9effa,stroke:#0079c2,color:#003a69,stroke-width:2px
  classDef process fill:#f4f7f9,stroke:#7890a0,color:#293d4d
  classDef target fill:#003a69,stroke:#0079c2,color:#ffffff,stroke-width:2px
```

## Network Properties

| Source class | Target class | Direct fields | Computed properties |
| --- | --- | --- | --- |
| `ACBus` | `PLEXOSNode` | `name`, `uuid` | `ac_voltage_magnitude`, `category`, `slack` flag, `load_participation`, `units`, `voltage` |
| `Area` | `PLEXOSRegion` | `name`, `uuid`, `category` | `ext`, `load`, `units` |
| `LoadZone` | `PLEXOSZone` | `name`, `uuid`, `category` | `units` |
| `Line` / `MonitoredLine` | `PLEXOSLine` | `name`, `category`, `resistance`/`reactance`, `uuid` | `losses`, `flow_limits`, `wheeling_charges`, `units` |
| HVDC line variants | `PLEXOSLine` | `name`, `category`, `resistance`/`reactance` where available, `uuid` | `losses`, `flow_limits`, `units` |
| Transformer variants | `PLEXOSTransformer` | `name`/`category`, `uuid` | `resistance`/`reactance`, `rating`, `susceptance`, `units` |

Three-winding transformer rules repeat the source class with different winding
membership targets. The exporter helpers add the required PLEXOS memberships
for nodes, lines, and transformers after rule application.
Each winding's Units is enabled only when both the transformer and that winding
are available.

Bus base voltage is converted to kV without rounding, and bus voltage magnitude
is exported in per unit. Missing or invalid values trigger warnings and use the
PLEXOS defaults of 0 kV and 1 pu, respectively.

Sienna `REF` and `SLACK` buses both receive the explicit Node `Is Slack Bus`
flag. PLEXOS has no separate flag for these Sienna types, so a `SLACK` bus
is imported back as `REF` and triggers a warning during export. Regional
`Reference Node` memberships serve a separate purpose and may also be
assigned to buses that are not electrical references. This mapping preserves
the reference designation in the XML; it does not establish how a PLEXOS
solver uses that flag.

Lines, transformer windings and batteries connected to an offline
node are exported with `Units = 0`, with a warning naming the device and node.
Otherwise, battery Units also reflects its Sienna availability.
Generator Units is not changed based on the connected node.

For two-winding tap and phase-shifting transformers, the tap ratio is written
to `AC Tap Ratio`; the phase angle is converted from radians to degrees for
`AC Fixed Shift Angle`. Tap ratios must be finite and positive, and phase
angles must be finite and representable in degrees. This numeric mapping
reverses the import mapping; electrical equivalence in PLEXOS has not been
independently validated.

PLEXOS line export does not preserve Sienna's per-end shunt conductance.
Translation warns when a line has nonzero shunt conductance.

Two-winding resistance and reactance are converted from the transformer's Sienna
device MVA base to `plexos_mva_base` (100 MVA by default); three-winding values
are converted from each winding's device base. Set this translation
option to the same value as the PLEXOS transmission MVA Base in the exporter
simulation configuration. AC line impedances are copied unchanged, so rebase
them before export if they are not already on that base.
The conversion retains Sienna's winding voltage-base convention; it does not
change transformer voltage or tap settings.
For PowerSystems.jl RAW parsing, the stored star legs have already been derived
from the pair impedances on a common base, then expressed on their respective
device bases. Converting those legs to the PLEXOS base preserves their pairwise sums.
Before translation, all three winding bases must be finite and positive and
all winding impedances must be finite. Otherwise translation raises an error
identifying the transformer and invalid field instead of returning partial windings.
Two-winding transformers likewise require a finite, positive `base_power` and
finite `r` and `x`. Conversions that overflow or underflow to zero fail before
translation for both transformer types.

## Generator Properties

All of the following Sienna source classes export as `PLEXOSGenerator`:

| Source class | Direct fields | Computed properties |
| --- | --- | --- |
| `ThermalStandard` | `name`, `uuid` | `category`, `capacity`, `rating`, `fuel_price`, heat-rate fields, `commitment`, outage/maintenance rates, `ramps`, `minimum_levels`, `start`/`shutdown_costs`, `units` |
| `ThermalMultiStart` | `name`, `uuid` | thermal properties plus multi-start/`commitment` fields |
| `HydroDispatch` | `name`, `uuid` | `category`, `capacity`, `energy/day`, `ramps`, outage/maintenance rates, pump/load fields where applicable |
| `HydroEnergyReservoir` | `name`, `uuid` | hydro generator `capacity`, `energy`, `ramps`, and operating fields |
| `HydroTurbine` | `name`, `uuid` | `category`, `capacity`, `ramps`, pump/load fields, operating costs |
| `HydroPumpTurbine` | `name`, `uuid` | `category`, `capacity`, `ramps`, pump efficiency/load, operating costs |
| `RenewableDispatch` | `name`, `uuid` | `category`, `commitment`, `load_subtracter`, `capacity`, `rating`, `units` |
| `RenewableNonDispatch` | `name`, `uuid` | `category`, `commitment`, `load_subtracter`, `capacity`, `rating`, `units` |

The target PLEXOS category is assigned by the rule defaults and source family.
This is the reverse of PLEXOS-to-Sienna category selection: Sienna's richer
technology classes collapse into the single PLEXOS generator model.
`Max Capacity` uses `active_power_limits.max` converted from the generator's
per-unit base to MW when present, including when it is zero. When that limit
is absent, it falls back to the generator rating. The separate `Rating` property
continues to use the Sienna rating.

## Storage, Reserves, and Interfaces

| Source class | Target class | Property highlights |
| --- | --- | --- |
| `HydroReservoir` | `PLEXOSStorage` | `name`, `initial`/`max_volume`, `natural_inflow`, `ext`, `uuid` |
| `EnergyReservoirStorage` | `PLEXOSBattery` | `name`, `capacity`, `SOC`, charge/discharge efficiency, `max_power`, outage/maintenance rates, `cycles` |
| `VariableReserve` | `PLEXOSReserve` | `name`/`category`, `duration`, `minimum_provision`, `timeframe`, `type`, `VORS`, `ext` |
| `TransmissionInterface` | `PLEXOSInterface` | `name`/`category`, `minimum`/`maximum_flow`, `ext`, `units` |

Time-series and membership helpers are part of the property translation
workflow. They attach generator profiles and create the PLEXOS relationships
that cannot be represented by scalar field maps alone.

Reserve requirement profiles are exported as PLEXOS `Min Provision` in MW.
When a source profile specifies the PowerSystems `get_requirement` multiplier,
the translator multiplies the profile by the reserve requirement and system
MVA base. Profiles without a multiplier are interpreted as system-base
per-unit values and converted to MW using the system base alone. Unsupported
scaling functions cause translation to fail rather than exporting incorrect values.
