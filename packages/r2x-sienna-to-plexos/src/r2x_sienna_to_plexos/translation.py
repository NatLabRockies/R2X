from __future__ import annotations

import json
import logging
import math
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import replace
from importlib.resources import files
from typing import Any, cast

from infrasys.time_series_manager import TimeSeriesManager
from infrasys.time_series_models import TimeSeriesStorageType
from infrasys.utils.sqlite import create_in_memory_db
from plexosdb import CollectionEnum
from pydantic import ValidationError
from r2x_plexos.models import (
    PLEXOSBattery,
    PLEXOSLine,
    PLEXOSMembership,
    PLEXOSNode,
    PLEXOSTransformer,
)
from r2x_sienna.models import (
    Line,
    MonitoredLine,
    PhaseShiftingTransformer,
    PhaseShiftingTransformer3W,
    TapTransformer,
    Transformer2W,
    Transformer3W,
)
from r2x_sienna.models.named_tuples import FromTo_ToFrom
from r2x_sienna.units import get_magnitude

from r2x_core import PluginContext, Rule, System, apply_rules_to_context, expose_plugin
from r2x_core.rules import AllOfFilter, GetterFilter
from r2x_sienna_to_plexos.plugin_config import SiennaToPlexosConfig

from .getters import _convert_3w_impedance, _convert_transformer_impedance, should_translate_generator
from .getters_mappings import SOURCE_GENERATOR_TYPES
from .getters_utils import (
    ensure_battery_node_memberships,
    ensure_deduplicate_lines,
    ensure_generator_node_memberships,
    ensure_generator_time_series,
    ensure_head_storage_generator_membership,
    ensure_interface_line_memberships,
    ensure_line_node_memberships,
    ensure_pumped_hydro_storages_created,
    ensure_reference_node_memberships,
    ensure_region_node_memberships,
    ensure_reserve_battery_memberships,
    ensure_reserve_generator_memberships,
    ensure_reserve_time_series,
    ensure_source_conflicts_resolved,
    ensure_tail_storage_generator_membership,
    ensure_transformer_node_memberships,
    ensure_zone_consolidation,
)

logger = logging.getLogger(__name__)


def _validate_two_winding_taps(system: System) -> None:
    for transformer in system.get_components(TapTransformer, PhaseShiftingTransformer):
        if not math.isfinite(transformer.tap) or transformer.tap <= 0:
            raise ValueError(f"Transformer {transformer.name!r} has invalid tap={transformer.tap!r}")
        if isinstance(transformer, PhaseShiftingTransformer) and not math.isfinite(
            math.degrees(transformer.α)
        ):
            raise ValueError(f"Transformer {transformer.name!r} has invalid phase angle={transformer.α!r}")


def _validate_two_winding_impedances(system: System, context: PluginContext[Any]) -> None:
    for transformer in system.get_components(Transformer2W, TapTransformer, PhaseShiftingTransformer):
        base = transformer.base_power
        if base is None or not math.isfinite(base) or base <= 0:
            raise ValueError(
                f"Two-winding transformer {transformer.name!r} has invalid base_power={base!r}; "
                "the transformer base must be finite and positive"
            )
        for field in ("r", "x"):
            value = getattr(transformer, field)
            result = _convert_transformer_impedance(value, base, context, "two")
            if result.is_err():
                raise ValueError(
                    f"Two-winding transformer {transformer.name!r} has invalid {field}={value!r}: "
                    f"{result.err()}"
                )


def _warn_unexported_line_shunt_conductance(system: System) -> None:
    count = 0
    for line in system.get_components(Line, MonitoredLine):
        conductance = line.g
        if isinstance(conductance, Mapping):
            try:
                conductance = FromTo_ToFrom.model_validate(conductance)
            except ValidationError as error:
                raise ValueError(f"Line {line.name!r} has invalid shunt conductance: {error}") from error
        if conductance is not None and any(
            get_magnitude(value) != 0 for value in (conductance.from_to, conductance.to_from)
        ):
            count += 1
    if count:
        logger.warning(
            "Cannot export shunt conductance for %s line(s); these values will not survive a PLEXOS round-trip",
            count,
        )


def _disable_devices_on_offline_nodes(system: System) -> None:
    offline_nodes = {node.uuid: node.name for node in system.get_components(PLEXOSNode) if node.units <= 0}
    if not offline_nodes:
        return
    offline_by_device = defaultdict(set)
    for membership in system.get_supplemental_attributes(PLEXOSMembership):
        if (
            membership.collection in (CollectionEnum.Nodes, CollectionEnum.NodeFrom, CollectionEnum.NodeTo)
            and membership.child_object.uuid in offline_nodes
        ):
            offline_by_device[membership.parent_object.uuid].add(offline_nodes[membership.child_object.uuid])
    for device in system.get_components(PLEXOSBattery, PLEXOSLine, PLEXOSTransformer):
        if device.units <= 0:
            continue
        offline = offline_by_device.get(device.uuid)
        if offline:
            logger.warning(
                "Setting Units to 0 for %s %r because connected node(s) %s are unavailable",
                type(device).__name__,
                device.name,
                ", ".join(repr(name) for name in sorted(offline)),
            )
            device.units = 0


def _validate_three_winding_transformers(system: System, context: PluginContext) -> None:
    for transformer in system.get_components(Transformer3W, PhaseShiftingTransformer3W):
        for field in ("base_power_12", "base_power_23", "base_power_13"):
            value = getattr(transformer, field, None)
            if value is None or not math.isfinite(value) or value <= 0:
                raise ValueError(
                    f"Three-winding transformer {transformer.name!r} has invalid {field}={value!r}; "
                    "the winding base must be finite and positive"
                )

        for field, base in (
            ("r_primary", transformer.base_power_12),
            ("x_primary", transformer.base_power_12),
            ("r_secondary", transformer.base_power_23),
            ("x_secondary", transformer.base_power_23),
            ("r_tertiary", transformer.base_power_13),
            ("x_tertiary", transformer.base_power_13),
        ):
            value = getattr(transformer, field, None)
            if value is None or not math.isfinite(value):
                raise ValueError(
                    f"Three-winding transformer {transformer.name!r} has invalid {field}={value!r}; "
                    "the impedance must be finite"
                )
            result = _convert_3w_impedance(value, base, context)
            if result.is_err():
                raise ValueError(
                    f"Three-winding transformer {transformer.name!r} has invalid {field}={value!r}: "
                    f"{result.err()}"
                )


@expose_plugin
def sienna_to_plexos(system: System, config: SiennaToPlexosConfig) -> System:
    """
    Perform the Sienna to PLEXOS translation.

    Args:
        system: The input Sienna system to be translated.

    Returns:
        The translated PLEXOS system.
    """
    context = PluginContext(source_system=system, config=config)
    _validate_two_winding_taps(system)
    _validate_two_winding_impedances(system, context)
    _validate_three_winding_transformers(system, context)
    _warn_unexported_line_shunt_conductance(system)
    rules_path = files("r2x_sienna_to_plexos.config") / "rules.json"
    rules = Rule.from_records(json.loads(rules_path.read_text()))
    generator_types = {component_type.__name__ for component_type in SOURCE_GENERATOR_TYPES} - {"Source"}
    generator_filter = GetterFilter(kind="getter", getter=should_translate_generator, op="eq", values=[True])
    context.rules = tuple(
        replace(
            rule,
            filter=(
                AllOfFilter(kind="all_of", filters=[rule.filter, generator_filter])
                if rule.filter is not None
                else generator_filter
            ),
        )
        if rule.system == "source"
        and isinstance(rule.source_type, str)
        and rule.source_type in generator_types
        and rule.target_type == "PLEXOSGenerator"
        else rule
        for rule in rules
    )

    source_system = cast(Any, context.source_system)
    tmp_ts_dir = source_system.get_time_series_directory()
    connection = create_in_memory_db()
    ts_manager = TimeSeriesManager(
        connection,
        time_series_directory=tmp_ts_dir,
        time_series_storage_type=TimeSeriesStorageType.ARROW,
        permanent=True,
    )

    # Share one database so supplemental attributes persist with time-series metadata.
    plexos_system = System(
        name="PLEXOS",
        auto_add_composed_components=True,
        con=connection,
        time_series_manager=ts_manager,
    )
    context.target_system = plexos_system

    apply_rules_to_context(context)
    ensure_reserve_time_series(context)
    ensure_deduplicate_lines(context)
    ensure_source_conflicts_resolved(context)
    ensure_zone_consolidation(context)
    ensure_generator_time_series(context)
    ensure_region_node_memberships(context)
    ensure_reference_node_memberships(context)
    ensure_generator_node_memberships(context)
    ensure_battery_node_memberships(context)
    ensure_reserve_battery_memberships(context)
    ensure_reserve_generator_memberships(context)
    ensure_transformer_node_memberships(context)
    ensure_line_node_memberships(context)
    ensure_interface_line_memberships(context)
    ensure_head_storage_generator_membership(context)
    ensure_tail_storage_generator_membership(context)
    ensure_pumped_hydro_storages_created(context)
    _disable_devices_on_offline_nodes(plexos_system)

    return context.target_system
