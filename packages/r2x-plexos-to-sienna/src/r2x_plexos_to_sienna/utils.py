"""Utility helpers for PLEXOS-to-Sienna translation."""

from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import timedelta
from importlib.resources import files
from typing import Any, TypeVar

import numpy as np
from infrasys import Component, SingleTimeSeries
from infrasys.exceptions import ISNotStored, ISOperationNotAllowed
from infrasys.normalization import NormalizationByValue
from loguru import logger
from plexosdb import CollectionEnum
from r2x_plexos.models import (
    PLEXOSGenerator,
    PLEXOSLine,
    PLEXOSNode,
    PLEXOSPurchaser,
    PLEXOSRegion,
    PLEXOSReserve,
    PLEXOSStorage,
    PLEXOSTransformer,
)
from r2x_sienna.exporter import set_time_series_scaling_factor_multiplier
from r2x_sienna.models import (
    HydroDispatch,
    HydroPumpTurbine,
    HydroReservoir,
    HydroTurbine,
    PowerLoad,
    RenewableDispatch,
    RenewableNonDispatch,
    VariableReserve,
)
from r2x_sienna.models.enums import (
    PrimeMoversType,
    ThermalFuels,
)
from r2x_sienna.models.named_tuples import (
    MinMax,
)
from r2x_sienna.units import ActivePower, get_magnitude

from r2x_core import Err, Ok, PluginContext, Result, System, replace_single_time_series
from r2x_core.rules import AllOfFilter, GetterFilter

from .constants import (
    _FUEL_KEYWORDS,
    _GENERATOR_FAMILY_BY_SLUG,
    _GENERATOR_FAMILY_KEYWORDS,
    _PLEXOS_TO_SIENNA_TARGET_TYPES,
    _PRIME_MOVER_KEYWORDS,
    P2S_DISTRIBUTED_NODE_LOADS_KEY,
    P2S_NODE_NUMBER_CACHE_KEY,
    P2S_SYNTHETIC_SCALAR_LOADS_KEY,
    P2S_TS_PENDING_CACHE_KEY,
    PLEXOS_NUMBER_BASE,
)

TComponent = TypeVar("TComponent", bound=Component)
_LOAD_PROFILE_NAMES = {"max_active_power", "load", "fixed_load"}
_TIME_SERIES_OWNER_BATCH = 500
_voltage_logger = logging.getLogger(__name__)


def _resolve_base_voltage(component: PLEXOSNode, context: PluginContext) -> Result[float, ValueError]:
    """Resolve node base voltage in kV, or return an error if no valid value or fallback exists."""
    voltage = component.voltage
    if not math.isfinite(voltage) or voltage <= 0:
        fallback = getattr(context.config, "fallback_base_voltage_kv", None)
        if fallback is None:
            return Err(
                ValueError(
                    f"Node {component.name!r} has no valid base voltage in kV; "
                    "set its PLEXOS Voltage or configure fallback_base_voltage_kv"
                )
            )
        _voltage_logger.warning(
            "Node '%s' has no valid base voltage in kV; using configured fallback %s kV",
            component.name,
            fallback,
        )
        return Ok(fallback)
    return Ok(float(voltage))


def _first_numeric(value: Any) -> float:
    """Extract a scalar float, using the first PLEXOS band for mappings."""
    if isinstance(value, Mapping):
        value = value.get(1, next(iter(value.values()), 0.0))
        return float(value)

    values = getattr(value, "values", None)
    if values is not None:
        values_any: Any = values() if callable(values) else values
        try:
            return float(values_any[0])
        except (IndexError, KeyError, TypeError):
            pass
    return float(value)


def _get_pending_ts_cache(context: PluginContext) -> dict[str, Any]:
    cache = context.metadata.setdefault(P2S_TS_PENDING_CACHE_KEY, {})
    return cache


def _pending_key_for_source(component: Any) -> str:
    name = getattr(component, "name", "") or ""
    cls_name = type(component).__name__
    return f"{cls_name}:{name}"


def _get_target_types_for_source(component: Any) -> list[type[Component]]:
    for source_type, target_types in _PLEXOS_TO_SIENNA_TARGET_TYPES.items():
        if isinstance(component, source_type):
            return list(target_types)
    return []


def _get_target_components_by_name(
    target_system: System, component_type: type[TComponent], name: str
) -> list[TComponent]:
    try:
        return [target_system.get_component(component_type, name)]
    except ISNotStored:
        return []
    except ISOperationNotAllowed:
        return [
            component
            for component in target_system.get_components(component_type)
            if getattr(component, "name", None) == name
        ]


def _get_target_component_by_name(
    target_system: System, component_type: type[TComponent], name: str
) -> TComponent | None:
    components = _get_target_components_by_name(target_system, component_type, name)
    return components[0] if components else None


def _get_region_node_names(source_system: System, region: PLEXOSRegion) -> set[str]:
    node_names: set[str] = set()
    for membership in source_system.get_supplemental_attributes_with_component(region):
        if getattr(membership, "collection", None) != CollectionEnum.Region:
            continue
        parent = getattr(membership, "parent_object", None)
        if parent is None:
            continue
        # Serialized memberships restore parent_object as a plain PLEXOSObject copy,
        # so resolve the stored component before checking its type.
        try:
            parent = source_system.get_component_by_uuid(parent.uuid)
        except ISNotStored:
            continue
        if isinstance(parent, PLEXOSNode):
            node_names.add(parent.name)
    return node_names


def _get_generator_storage_names(
    source_system: System, generator: PLEXOSGenerator
) -> dict[CollectionEnum, str]:
    """Return the head/tail storage names a generator is linked to through its memberships."""
    storages: dict[CollectionEnum, str] = {}
    for membership in source_system.get_supplemental_attributes_with_component(generator):
        collection = getattr(membership, "collection", None)
        if collection not in (CollectionEnum.HeadStorage, CollectionEnum.TailStorage):
            continue
        # Compare by UUID because memberships loaded from an artifact hold plain object copies.
        parent = getattr(membership, "parent_object", None)
        child = getattr(membership, "child_object", None)
        if parent is None or child is None or parent.uuid != generator.uuid:
            continue
        storages[collection] = child.name
    return storages


def link_hydro_reservoir_turbines(context: PluginContext) -> None:
    """Attach hydro units to the reservoirs they draw from and release into.

    PLEXOS links a generator to its upper reservoir with Head Storage and to its lower
    reservoir with Tail Storage. PowerSystems stores the same topology on the reservoirs:
    the turbine is downstream of the head reservoir and upstream of the tail reservoir.
    """
    source_system = context.source_system
    target_system = context.target_system
    if source_system is None or target_system is None:
        return

    for generator in source_system.get_components(PLEXOSGenerator):
        storages = _get_generator_storage_names(source_system, generator)
        if not storages:
            continue
        turbine = _get_target_component_by_name(target_system, HydroPumpTurbine, generator.name)
        if turbine is None:
            turbine = _get_target_component_by_name(target_system, HydroTurbine, generator.name)
        if turbine is None:
            continue

        for collection, field_name in (
            (CollectionEnum.HeadStorage, "downstream_turbines"),
            (CollectionEnum.TailStorage, "upstream_turbines"),
        ):
            storage_name = storages.get(collection)
            if storage_name is None:
                continue
            reservoir = _get_target_component_by_name(target_system, HydroReservoir, storage_name)
            if reservoir is None:
                logger.warning(
                    "Hydro unit '{}' references storage '{}' with no translated HydroReservoir",
                    generator.name,
                    storage_name,
                )
                continue
            linked = list(getattr(reservoir, field_name))
            if not any(existing.uuid == turbine.uuid for existing in linked):
                setattr(reservoir, field_name, [*linked, turbine])


def _has_load_profile(source_system: System, component: Any) -> bool:
    return any(
        metadata.name in _LOAD_PROFILE_NAMES
        for metadata in source_system.list_time_series_metadata(component)
    )


def _has_scalar_load(value: Any) -> bool:
    return value is not None and bool(_first_numeric(value))


def _has_explicit_load_participation_factor(node: PLEXOSNode) -> bool:
    return "load_participation_factor" in node.model_fields_set


def _has_node_load(source_system: System, node: PLEXOSNode) -> bool:
    return (
        _has_scalar_load(node.load)
        or _has_scalar_load(node.fixed_load)
        or _has_load_profile(source_system, node)
    )


def _region_has_node_load(source_system: System, region: PLEXOSRegion) -> bool:
    node_names = _get_region_node_names(source_system, region)
    return any(
        node.name in node_names and _has_node_load(source_system, node)
        for node in source_system.get_components(PLEXOSNode)
    )


def prepare_load_rules(context: PluginContext) -> None:
    """Avoid creating loads that will be pruned, and reject remaining name collisions."""
    source = context.source_system
    if source is None:
        raise ValueError("A source system is required to prepare load rules")

    node_components = list(source.get_components(PLEXOSNode))
    regions = list(source.get_components(PLEXOSRegion))
    purchasers = list(source.get_components(PLEXOSPurchaser))
    for source_type, components in (
        ("PLEXOSNode", node_components),
        ("PLEXOSRegion", regions),
        ("PLEXOSPurchaser", purchasers),
    ):
        duplicates = sorted(name for name, count in Counter(c.name for c in components).items() if count > 1)
        if duplicates:
            raise ValueError(f"Cannot translate duplicate {source_type} name {duplicates[0]!r}")

    nodes = {node.name: node for node in node_components}
    node_demand = {name for name, node in nodes.items() if _has_node_load(source, node)}
    retained_regions: set[str] = set()
    distributed_nodes: set[str] = set()
    for region in regions:
        node_names = _get_region_node_names(source, region)
        has_demand = _has_scalar_load(region.load) or _has_load_profile(source, region)
        if not has_demand:
            continue
        if len(node_names) == 1:
            if not node_names & node_demand:
                retained_regions.add(region.name)
            continue
        for name in node_names:
            node = nodes[name]
            lpf = node.load_participation_factor
            if _has_explicit_load_participation_factor(node) and lpf is not None and _first_numeric(lpf) > 0:
                distributed_nodes.add(name)

    retained_nodes = node_demand | distributed_nodes
    owners: dict[str, str] = {}
    for source_type, names in (
        ("PLEXOSRegion", retained_regions),
        ("PLEXOSNode", retained_nodes),
        ("PLEXOSPurchaser", {p.name for p in purchasers}),
    ):
        for name in sorted(names):
            if name in owners:
                raise ValueError(
                    f"Cannot translate duplicate PowerLoad name {name!r} from "
                    f"{owners[name]} and {source_type}"
                )
            owners[name] = source_type

    def retain_load(component: PLEXOSRegion | PLEXOSNode, context: PluginContext) -> Result[bool, ValueError]:
        names = retained_regions if isinstance(component, PLEXOSRegion) else retained_nodes
        return Ok(component.name in names)

    load_filter = GetterFilter(kind="getter", getter=retain_load, op="eq", values=[True])
    context.rules = tuple(
        replace(
            rule,
            filter=(
                AllOfFilter(kind="all_of", filters=[rule.filter, load_filter])
                if rule.filter is not None
                else load_filter
            ),
        )
        if rule.source_type in ("PLEXOSRegion", "PLEXOSNode") and rule.target_type == "PowerLoad"
        else rule
        for rule in context.rules
    )


def _get_source_load(target_system: System, source_component: Component) -> PowerLoad | None:
    try:
        target = target_system.get_component_by_uuid(source_component.uuid)
    except ISNotStored:
        return None
    if not isinstance(target, PowerLoad):
        raise ValueError(f"Expected PowerLoad for {source_component.label}, got {type(target).__name__}")
    return target


def _get_targets_for_source(context: PluginContext, source_component: Any) -> list[Any]:
    if context.target_system is None:
        return []

    if isinstance(source_component, (PLEXOSRegion, PLEXOSNode, PLEXOSPurchaser)):
        load = _get_source_load(context.target_system, source_component)
        return [load] if load is not None else []

    name = getattr(source_component, "name", None)
    if not name:
        return []
    targets: list[Any] = []
    for target_type in _get_target_types_for_source(source_component):
        targets.extend(_get_target_components_by_name(context.target_system, target_type, name))
    return targets


def _get_hydro_budget_values(ts: SingleTimeSeries, capacity: float) -> np.ndarray:
    """Distribute period energy limits in GWh over represented hours as capacity factors."""
    if ts.resolution != timedelta(hours=1):
        raise ValueError("PLEXOS hydro energy limits must be expanded to hourly time series")
    if capacity <= 0:
        raise ValueError("Hydro budget conversion requires a positive generator capacity")

    if ts.name not in {
        "max_energy_day",
        "max_energy_week",
        "max_energy_month",
        "max_energy_year",
    }:
        raise ValueError(f"Hydro budget conversion is not supported for {ts.name}")
    timestamps = (ts.initial_timestamp + index * ts.resolution for index in range(len(ts.data)))
    if ts.name == "max_energy_day":
        periods = [time.date() for time in timestamps]
    elif ts.name == "max_energy_month":
        periods = [(time.year, time.month) for time in timestamps]
    elif ts.name == "max_energy_week":
        # PLEXOS weeks are consecutive horizon intervals, not ISO calendar weeks.
        periods = [index // (7 * 24) for index in range(len(ts.data))]
    else:
        periods = [time.year for time in timestamps]

    # Divide by represented hours so partial periods at either horizon edge preserve their budgets.
    counts = Counter(periods)
    hours = np.array([counts[period] for period in periods])

    return np.asarray(ts.data) * 1000.0 / (capacity * hours)


def _attach_source_time_series_if_target_exists(source_component: Any, context: PluginContext) -> bool:
    if context.source_system is None or context.target_system is None:
        return True
    if isinstance(source_component, PLEXOSRegion):
        if len(_get_region_node_names(context.source_system, source_component)) != 1 or _region_has_node_load(
            context.source_system, source_component
        ):
            return True
        if not _has_scalar_load(source_component.load) and not _has_load_profile(
            context.source_system, source_component
        ):
            return True
    if not context.source_system.time_series.has_time_series(source_component):
        return True

    metadata_list = list(context.source_system.time_series.list_time_series_metadata(source_component))
    if not metadata_list:
        return True

    targets = _get_targets_for_source(context, source_component)
    if not targets:
        return False

    for metadata in metadata_list:
        features = getattr(metadata, "features", {}) or {}
        ts_list = context.source_system.list_time_series(source_component, name=metadata.name, **features)
        if not ts_list:
            continue

        source_ts = ts_list[0]
        if not isinstance(source_ts, SingleTimeSeries):
            continue
        for target_component in targets:
            load = (
                isinstance(source_component, (PLEXOSRegion, PLEXOSNode, PLEXOSPurchaser))
                and isinstance(target_component, PowerLoad)
                and source_ts.name in {"max_active_power", "load", "fixed_load"}
            )
            reserve_requirement = (
                isinstance(source_component, PLEXOSReserve)
                and isinstance(target_component, VariableReserve)
                and str(source_ts.name).strip().lower().replace("-", "_").replace(" ", "_")
                in {"requirement", "min_provision"}
            )
            hydro_reservoir = isinstance(source_component, PLEXOSStorage) and isinstance(
                target_component, HydroReservoir
            )
            target_name = source_ts.name
            if load:
                target_name = "max_active_power"
            elif reserve_requirement:
                target_name = "requirement"
            elif hydro_reservoir and source_ts.name == "natural_inflow":
                target_name = "inflow"
                if context.target_system.has_time_series(
                    target_component,
                    name=source_ts.name,
                    time_series_type=SingleTimeSeries,
                    **features,
                ):
                    context.target_system.remove_time_series(
                        target_component,
                        name=source_ts.name,
                        time_series_type=SingleTimeSeries,
                        **features,
                    )
            data = source_ts.data
            normalization = None
            if load:
                capacity = get_magnitude(target_component.max_active_power) * get_magnitude(
                    target_component.base_power
                )
                if capacity <= 0 and np.any(data):
                    profile_peak = float(np.max(data))
                    base_power = get_magnitude(target_component.base_power)
                    if profile_peak <= 0 or base_power <= 0:
                        raise ValueError(
                            f"Load profile requires a positive maximum for {target_component.name}"
                        )
                    target_component.max_active_power = ActivePower(profile_peak / base_power, "MW")
                    capacity = profile_peak
                normalization = NormalizationByValue(value=capacity or 1.0)
            hydro = isinstance(source_component, PLEXOSGenerator) and (
                isinstance(target_component, HydroDispatch)
                or (
                    isinstance(target_component, RenewableNonDispatch)
                    and target_component.prime_mover_type == PrimeMoversType.HY
                )
            )
            if hydro:
                capacity = _first_numeric(source_component.max_capacity)
                budget_names = {
                    "max_energy_day",
                    "max_energy_week",
                    "max_energy_month",
                    "max_energy_year",
                }
                if isinstance(target_component, HydroDispatch) and source_ts.name in budget_names:
                    periods = {
                        item.name
                        for item in metadata_list
                        if item.name in budget_names and (getattr(item, "features", {}) or {}) == features
                    }
                    if len(periods) > 1:
                        raise ValueError(
                            f"Multiple hydro budget periods are not supported for {source_component.name}"
                        )
                    data = _get_hydro_budget_values(source_ts, capacity)
                    target_name = "hydro_budget"
                elif source_ts.name in {"max_active_power", "max_energy_hour", "fixed_load"}:
                    if capacity <= 0:
                        raise ValueError("Hydro power normalization requires a positive generator capacity")
                    target_name = "max_active_power"
                    normalization = NormalizationByValue(value=capacity)
            if context.target_system.has_time_series(
                target_component,
                name=target_name,
                time_series_type=SingleTimeSeries,
                **features,
            ):
                continue
            target_ts = SingleTimeSeries.from_array(
                data=data,
                name=target_name,
                initial_timestamp=source_ts.initial_timestamp,
                resolution=source_ts.resolution,
                normalization=normalization,
            )
            try:
                context.target_system.add_time_series(target_ts, target_component, **features)
            except Exception:
                logger.debug(
                    "Failed attaching time series '{}' to '{}'",
                    source_ts.name,
                    getattr(target_component, "name", "<unknown>"),
                )
                continue
            if (hydro or load) and target_name == "max_active_power":
                set_time_series_scaling_factor_multiplier(
                    context.target_system, target_component, target_name, "get_max_active_power"
                )
    return True


def normalize_renewable_max_active_power_time_series(context: PluginContext) -> None:
    """Normalize renewable MW profiles for PowerSystems scaling."""
    source_system = context.source_system
    target_system = context.target_system
    if source_system is None or target_system is None:
        return

    renewable_targets_by_name: dict[str, list[RenewableDispatch | RenewableNonDispatch]] = {}
    for target_type in (RenewableDispatch, RenewableNonDispatch):
        for target_generator in target_system.get_components(target_type):
            renewable_targets_by_name.setdefault(target_generator.name, []).append(target_generator)

    for source_generator in source_system.get_components(PLEXOSGenerator):
        for target_generator in renewable_targets_by_name.get(source_generator.name, []):
            if (
                isinstance(target_generator, RenewableNonDispatch)
                and target_generator.prime_mover_type == PrimeMoversType.HY
            ):
                continue

            metadata_records = target_system.list_time_series_metadata(
                target_generator,
                name="max_active_power",
                time_series_type=SingleTimeSeries,
            )
            if not metadata_records:
                continue

            capacity = _first_numeric(source_generator.max_capacity)
            if capacity <= 0.0:
                has_nonzero_values = any(
                    np.any(
                        target_system.get_time_series(
                            target_generator,
                            name="max_active_power",
                            time_series_type=SingleTimeSeries,
                            **metadata.features,
                        ).data_array
                    )
                    for metadata in metadata_records
                )
                if has_nonzero_values:
                    raise ValueError(
                        f"Renewable power normalization requires a positive capacity for "
                        f"{target_generator.name}"
                    )
                capacity = 1.0

            for metadata in metadata_records:
                profile = target_system.get_time_series(
                    target_generator,
                    name="max_active_power",
                    time_series_type=SingleTimeSeries,
                    **metadata.features,
                )
                normalized_profile = SingleTimeSeries.from_array(
                    data=profile.data_array,
                    name=profile.name,
                    initial_timestamp=profile.initial_timestamp,
                    resolution=profile.resolution,
                    normalization=NormalizationByValue(value=capacity),
                )
                replace_single_time_series(
                    target_system,
                    target_generator,
                    normalized_profile,
                    **metadata.features,
                )

            set_time_series_scaling_factor_multiplier(
                target_system,
                target_generator,
                "max_active_power",
                "get_max_active_power",
            )


def _find_reference_timeline(system: System) -> tuple[SingleTimeSeries, dict[str, Any]] | None:
    """Return the first SingleTimeSeries in the system, checking profiled device types first."""
    preferred: tuple[type[Component], ...] = (
        PowerLoad,
        RenewableDispatch,
        RenewableNonDispatch,
        HydroDispatch,
        VariableReserve,
    )
    for component_type in preferred:
        for component in system.get_components(component_type):
            for metadata in system.list_time_series_metadata(component, time_series_type=SingleTimeSeries):
                features = dict(metadata.features or {})
                profile = system.get_time_series(
                    component, name=metadata.name, time_series_type=SingleTimeSeries, **features
                )
                return profile, features
    return None


def normalize_reservoir_inflow_time_series(context: PluginContext) -> None:
    """Express reservoir inflow as a peak-normalized profile scaled by ``inflow`` in MW.

    The Sienna exporter marks every reservoir ``inflow`` series with the ``get_inflow``
    scaling multiplier, so each reservoir needs an inflow series whose values are
    fractions of its scalar ``inflow``. Reservoirs whose PLEXOS inflow was constant
    receive a flat series on the shared timeline.
    """
    system = context.target_system
    if system is None:
        return

    reservoirs = list(system.get_components(HydroReservoir))
    timeline: SingleTimeSeries | None = None
    features: dict[str, Any] = {}
    unprofiled: list[HydroReservoir] = []
    for reservoir in reservoirs:
        records = system.list_time_series_metadata(
            reservoir, name="inflow", time_series_type=SingleTimeSeries
        )
        if not records:
            unprofiled.append(reservoir)
            continue
        for metadata in records:
            record_features = dict(metadata.features or {})
            profile = system.get_time_series(
                reservoir, name="inflow", time_series_type=SingleTimeSeries, **record_features
            )
            if timeline is None:
                timeline, features = profile, record_features
            data = np.asarray(profile.data_array, dtype=float)
            peak = float(np.max(data)) if data.size else 0.0
            reservoir.inflow = peak
            replace_single_time_series(
                system,
                reservoir,
                SingleTimeSeries.from_array(
                    data=data,
                    name="inflow",
                    initial_timestamp=profile.initial_timestamp,
                    resolution=profile.resolution,
                    normalization=NormalizationByValue(value=peak) if peak > 0.0 else None,
                ),
                **record_features,
            )

    if not unprofiled:
        return
    if timeline is None:
        reference = _find_reference_timeline(system)
        if reference is None:
            logger.warning(
                "Cannot build inflow time series for {} reservoirs without a reference timeline",
                len(unprofiled),
            )
            return
        timeline, features = reference
    for reservoir in unprofiled:
        inflow = float(reservoir.inflow or 0.0)
        system.add_time_series(
            SingleTimeSeries.from_array(
                data=np.full(len(timeline.data_array), 1.0 if inflow > 0.0 else 0.0),
                name="inflow",
                initial_timestamp=timeline.initial_timestamp,
                resolution=timeline.resolution,
            ),
            reservoir,
            **features,
        )


def normalize_reserve_requirement_time_series(context: PluginContext) -> None:
    """Normalize reserve MW profiles and their static requirement for PowerSystems scaling."""
    system = context.target_system
    if system is None:
        return

    for reserve in system.get_components(VariableReserve):
        metadata_records = system.list_time_series_metadata(
            reserve,
            name="requirement",
            time_series_type=SingleTimeSeries,
        )
        if not metadata_records:
            continue

        profiles = [
            (
                system.get_time_series(
                    reserve,
                    name="requirement",
                    time_series_type=SingleTimeSeries,
                    **metadata.features,
                ),
                metadata.features,
            )
            for metadata in metadata_records
        ]
        peak_requirement = max(float(np.max(profile.data_array)) for profile, _ in profiles)
        if peak_requirement <= 0.0:
            reserve.requirement = 0.0
            logger.warning(
                "Cannot normalize requirement time series for {} without a positive MW basis",
                reserve.name,
            )
            continue

        system_base = system.base_power
        if system_base is None or system_base <= 0.0:
            raise ValueError("Reserve normalization requires a positive system base power")
        reserve.requirement = peak_requirement / system_base

        for profile, features in profiles:
            normalized_profile = SingleTimeSeries.from_array(
                data=profile.data_array,
                name=profile.name,
                initial_timestamp=profile.initial_timestamp,
                resolution=profile.resolution,
                normalization=NormalizationByValue(value=peak_requirement),
            )
            replace_single_time_series(system, reserve, normalized_profile, **features)

        set_time_series_scaling_factor_multiplier(system, reserve, "requirement", "get_requirement")


def attach_constant_load_time_series(context: PluginContext) -> None:
    """Represent scalar source demand on available load timelines."""
    system = context.target_system
    if context.source_system is None or system is None:
        return
    scalar_loads = {}
    profiled_loads = set()
    for source in context.source_system.iter_all_components():
        if not isinstance(source, (PLEXOSRegion, PLEXOSNode, PLEXOSPurchaser)):
            continue
        targets = _get_targets_for_source(context, source)
        if isinstance(source, (PLEXOSRegion, PLEXOSNode, PLEXOSPurchaser)):
            scalar_loads.update((load.name, load) for load in targets)
        if any(
            metadata.name in _LOAD_PROFILE_NAMES
            for metadata in context.source_system.list_time_series_metadata(source)
        ):
            profiled_loads.update(load.name for load in targets)
    synthetic_scalar_loads = context.metadata.get(P2S_SYNTHETIC_SCALAR_LOADS_KEY, {})
    scalar_loads.update((load.name, load) for load in synthetic_scalar_loads.values())
    loads = [load for name, load in scalar_loads.items() if name not in profiled_loads]
    if not loads:
        return
    timelines = {}
    for load in system.get_components(PowerLoad):
        for metadata in system.list_time_series_metadata(load, name="max_active_power"):
            features = dict(metadata.features)
            key = tuple(sorted((name, repr(value)) for name, value in features.items()))
            if key not in timelines:
                reference = system.get_time_series(load, name="max_active_power", **features)
                timelines[key] = (reference, features)

    for reference, features in timelines.values():
        for load in loads:
            if system.has_time_series(load, name="max_active_power", **features):
                continue
            maximum = get_magnitude(load.max_active_power)
            demand = get_magnitude(load.active_power)
            profile = SingleTimeSeries.from_array(
                data=np.full(len(reference.data), demand),
                name="max_active_power",
                initial_timestamp=reference.initial_timestamp,
                resolution=reference.resolution,
                normalization=NormalizationByValue(value=maximum or 1.0),
            )
            system.add_time_series(profile, load, **features)
            set_time_series_scaling_factor_multiplier(
                system, load, "max_active_power", "get_max_active_power"
            )


def prune_region_loads(context: PluginContext) -> None:
    """Keep region loads only when they have demand and map unambiguously to one bus."""
    source_system = context.source_system
    target_system = context.target_system
    if source_system is None or target_system is None:
        return

    for region in source_system.get_components(PLEXOSRegion):
        node_names = _get_region_node_names(source_system, region)
        has_region_demand = _has_scalar_load(region.load) or _has_load_profile(source_system, region)
        has_node_demand = _region_has_node_load(source_system, region)
        if len(node_names) == 1 and not has_node_demand and has_region_demand:
            continue

        if has_region_demand:
            _distribute_region_load(context, region, node_names)
        load = _get_source_load(target_system, region)
        if load is not None:
            target_system.remove_component(load, cascade_down=False)


def _distribute_region_load(context: PluginContext, region: PLEXOSRegion, node_names: set[str]) -> None:
    """Split a multi-node region load onto its nodes by Load Participation Factor."""
    source_system = context.source_system
    target_system = context.target_system
    if source_system is None or target_system is None:
        return
    if not node_names:
        logger.warning("Skipping PLEXOS region load '{}' because it has no member nodes", region.name)
        return

    factors: dict[str, float] = {}
    negative = 0
    if len(node_names) == 1:
        factors[next(iter(node_names))] = 1.0
    else:
        for name in sorted(node_names):
            node = source_system.get_component(PLEXOSNode, name)
            if not _has_explicit_load_participation_factor(node):
                continue
            lpf = node.load_participation_factor
            value = 0.0 if lpf is None else _first_numeric(lpf)
            if value > 0.0:
                factors[name] = value
            elif value < 0.0:
                negative += 1

    total = sum(factors.values())
    if total <= 0.0:
        logger.warning(
            "Skipping PLEXOS region load '{}' because none of its {} nodes has a positive "
            "load participation factor",
            region.name,
            len(node_names),
        )
        return
    if negative:
        logger.warning(
            "Ignoring {} negative load participation factors in region '{}'", negative, region.name
        )
    # PLEXOS shares region demand by node LPF; normalizing keeps the region total exact.
    if not math.isclose(total, 1.0, rel_tol=0.01):
        logger.warning(
            "Load participation factors in region '{}' sum to {:.4f}; normalizing to 1",
            region.name,
            total,
        )

    profiles = [
        (
            source_system.get_time_series(region, name=metadata.name, **(metadata.features or {})),
            dict(metadata.features or {}),
        )
        for metadata in source_system.list_time_series_metadata(region)
        if metadata.name in _LOAD_PROFILE_NAMES
    ]
    scalar_mw = 0.0 if region.load is None else _first_numeric(region.load)
    distributed: set[str] = context.metadata.setdefault(P2S_DISTRIBUTED_NODE_LOADS_KEY, set())
    shares: list[tuple[PowerLoad, float, float]] = []
    existing_load_names: set[str] | None = None
    missing = 0
    for name, lpf in factors.items():
        node = source_system.get_component(PLEXOSNode, name)
        load = _get_source_load(target_system, node)
        if load is None:
            missing += 1
            continue
        is_synthetic_load = False
        if _has_node_load(source_system, node):
            share_load_name = f"{region.name}_{node.name}_region_load"
            if existing_load_names is None:
                existing_load_names = {existing.name for existing in target_system.get_components(PowerLoad)}
            if share_load_name in existing_load_names:
                raise ValueError(
                    f"Cannot create regional load share {share_load_name!r}; "
                    "a PowerLoad with that name already exists"
                )
            load = PowerLoad(
                name=share_load_name,
                bus=load.bus,
                base_power=load.base_power,
            )
            target_system.add_component(load)
            existing_load_names.add(share_load_name)
            is_synthetic_load = True
        base_power = get_magnitude(load.base_power)
        if base_power is None or base_power <= 0.0:
            raise ValueError(f"Distributed load '{name}' requires a positive base power")
        share = lpf / total
        scalar_pu = share * scalar_mw / base_power
        load.active_power = ActivePower(scalar_pu, "MW")
        load.max_active_power = ActivePower(scalar_pu, "MW")
        shares.append((load, share, base_power))
        distributed.add(name)
        if is_synthetic_load and scalar_mw != 0.0:
            context.metadata.setdefault(P2S_SYNTHETIC_SCALAR_LOADS_KEY, {})[load.uuid] = load

    for profile, features in profiles:
        if not isinstance(profile, SingleTimeSeries):
            continue
        data = np.asarray(profile.data_array)
        peak = float(np.max(data))
        if peak <= 0.0:
            continue
        owners = [
            (load, share, base_power)
            for load, share, base_power in shares
            if not target_system.has_time_series(load, name="max_active_power", **features)
        ]
        if not owners:
            continue
        # Every node's share normalizes to the same region profile, so store it once for all of them;
        # each node's max_active_power carries its share of the region peak.
        region_profile = SingleTimeSeries.from_array(
            data=data,
            name="max_active_power",
            initial_timestamp=profile.initial_timestamp,
            resolution=profile.resolution,
            normalization=NormalizationByValue(value=peak),
        )
        # infrasys adds one SQL OR term per owner; batching stays under SQLite's 1000-term
        # expression depth while re-adding the same series object stores its data only once.
        for start in range(0, len(owners), _TIME_SERIES_OWNER_BATCH):
            batch = owners[start : start + _TIME_SERIES_OWNER_BATCH]
            target_system.add_time_series(region_profile, *(load for load, _, _ in batch), **features)
        for load, share, base_power in owners:
            load.max_active_power = ActivePower(share * peak / base_power, "MW")
            set_time_series_scaling_factor_multiplier(
                target_system, load, "max_active_power", "get_max_active_power"
            )

    if missing:
        logger.warning(
            "Region '{}' load could not be placed on {} nodes without a translated PowerLoad",
            region.name,
            missing,
        )


def remove_unused_node_loads(context: PluginContext) -> None:
    """Remove node-load targets that have no scalar demand or load profile."""
    source_system = context.source_system
    target_system = context.target_system
    if source_system is None or target_system is None:
        return

    distributed = context.metadata.get(P2S_DISTRIBUTED_NODE_LOADS_KEY, set())
    for node in source_system.get_components(PLEXOSNode):
        load = _get_source_load(target_system, node)
        if load is None:
            continue

        if node.name not in distributed and not _has_node_load(source_system, node):
            target_system.remove_component(load, cascade_down=False)


def _sync_time_series_for_source(source_component: Any, context: PluginContext) -> None:
    pending = _get_pending_ts_cache(context)

    # Try flushing pending entries first so previous components can be attached as soon as targets exist.
    for key, pending_source in list(pending.items()):
        if _attach_source_time_series_if_target_exists(pending_source, context):
            pending.pop(key, None)

    if not _attach_source_time_series_if_target_exists(source_component, context):
        pending[_pending_key_for_source(source_component)] = source_component


@dataclass
class _NodeNumberState:
    counter: int = PLEXOS_NUMBER_BASE
    names: dict[str, int] = field(default_factory=dict)
    used: set[int] = field(default_factory=set)


def _reserve_plexos_number(value: Any, state: _NodeNumberState) -> int | None:
    try:
        candidate = int(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if candidate <= 0 or candidate in state.used:
        return None

    state.used.add(candidate)
    return candidate


def _next_plexos_number(state: _NodeNumberState) -> int:
    while True:
        state.counter += 1
        candidate = _reserve_plexos_number(state.counter, state)
        if candidate is not None:
            return candidate


def extract_number_from_name(name: str, context: PluginContext) -> int:
    """Return an assigned number or allocate one unique within the translation context."""
    state = _get_node_number_state(context)
    if name in state.names:
        return state.names[name]

    for match in re.finditer(r"(\d+)", name):
        candidate = _reserve_plexos_number(match.group(1), state)
        if candidate is not None:
            state.names[name] = candidate
            return candidate

    candidate = _next_plexos_number(state)
    state.names[name] = candidate
    return candidate


def _get_node_number_state(context: PluginContext) -> _NodeNumberState:
    state = context.metadata.get(P2S_NODE_NUMBER_CACHE_KEY)
    if state is None:
        state = _NodeNumberState()
        context.metadata[P2S_NODE_NUMBER_CACHE_KEY] = state
    return state


def get_plexos_node_number(component: Any, context: PluginContext) -> int:
    """Assign a unique positive number using the component number, name, or counter."""
    state = _get_node_number_state(context)
    name = getattr(component, "name", None)
    name = str(name) if name else None
    if name is not None and name in state.names:
        return state.names[name]

    number = _reserve_plexos_number(getattr(component, "number", None), state)
    if number is not None:
        if name is not None:
            state.names[name] = number
        return number

    if name is not None:
        return extract_number_from_name(name, context)

    return _next_plexos_number(state)


def _classify_generator_category(category: str | None) -> str:
    """Return the Sienna generator technology family for a PLEXOS category.

    Resolves canonical slugs exactly, then falls back to substring keyword
    matching on descriptive names. Unmatched categories default to ``thermal``.
    """
    return _classify_generator_category_with_fallback(category)[0]


def _classify_generator_category_with_fallback(category: str | None) -> tuple[str, bool]:
    key = (category or "").strip().casefold()
    if not key:
        return "thermal", True
    if key in _GENERATOR_FAMILY_BY_SLUG:
        return _GENERATOR_FAMILY_BY_SLUG[key], False
    for keyword, family in _GENERATOR_FAMILY_KEYWORDS:
        if keyword in key:
            return family, False
    return "thermal", True


def _get_prime_mover_type(category: str) -> PrimeMoversType:
    defaults_path = files("r2x_plexos_to_sienna.config") / "defaults.json"
    with defaults_path.open() as f:
        defaults = json.load(f)
    mapping = defaults.get("prime_mover_types", {})
    key = (category or "").strip().casefold()
    if key in mapping:
        return getattr(PrimeMoversType, mapping[key], PrimeMoversType.OT)
    for keyword, code in _PRIME_MOVER_KEYWORDS:
        if keyword in key:
            return getattr(PrimeMoversType, code, PrimeMoversType.OT)
    return PrimeMoversType.OT


def _get_fuel_type(category: str) -> ThermalFuels:
    """Map a generator category to a ThermalFuels enum value via defaults.json."""
    defaults_path = files("r2x_plexos_to_sienna.config") / "defaults.json"
    with defaults_path.open() as f:
        defaults = json.load(f)
    mapping = defaults.get("fuel_types", {})
    key = (category or "").strip().casefold()
    if key in mapping:
        return getattr(ThermalFuels, mapping[key], ThermalFuels.NATURAL_GAS)
    for keyword, name in _FUEL_KEYWORDS:
        if keyword in key:
            return getattr(ThermalFuels, name, ThermalFuels.NATURAL_GAS)
    return ThermalFuels.NATURAL_GAS


def _get_target_system_base_power(context: PluginContext) -> float:
    target_system = getattr(context, "target_system", None)
    value = getattr(target_system, "base_power", None)
    try:
        base_power = float(value) if value is not None else 100.0
    except (TypeError, ValueError, OverflowError):
        return 100.0
    return base_power if math.isfinite(base_power) and base_power > 0.0 else 100.0


def _to_per_unit_power(value: Any, base_power: float, default: float = 0.0) -> float:
    """Convert a scalar or PLEXOS banded power value from MW/Mvar to per-unit."""
    value = default if value is None else value
    return _first_numeric(value) / base_power


def _get_hvdc_active_power_limits(component: PLEXOSLine, context: PluginContext) -> MinMax:
    base_power = _get_target_system_base_power(context)
    min_flow_value = getattr(component, "min_flow", None)
    max_flow_value = getattr(component, "max_flow", None)
    min_flow = _first_numeric(min_flow_value) if min_flow_value is not None else 0.0
    max_flow = _first_numeric(max_flow_value) if max_flow_value is not None else 0.0
    return MinMax(min=min_flow / base_power, max=max_flow / base_power)


def _get_trf_phase_angle_radians(component: PLEXOSTransformer) -> float:
    angle_degrees = float(getattr(component, "ac_fixed_shift_angle", 0.0) or 0.0)
    return math.radians(angle_degrees)


def _get_transformer_base_power(component: PLEXOSTransformer) -> float:
    value = getattr(component, "base_power", None)
    try:
        base_power = float(value) if value is not None else 100.0
    except (TypeError, ValueError, OverflowError):
        return 100.0
    return base_power if math.isfinite(base_power) and base_power > 0.0 else 100.0
