from __future__ import annotations

import json
from importlib.resources import files

from infrasys.time_series_manager import TimeSeriesManager
from infrasys.time_series_models import TimeSeriesStorageType
from infrasys.utils.sqlite import create_in_memory_db

from r2x_core import PluginContext, Rule, System, apply_rules_to_context, expose_plugin
from r2x_reeds_to_plexos.plugin_config import ReedsToPlexosConfig

from .getters import prepare_generator_ramp_rates
from .getters_utils import (
    attach_fuels_to_generators,
    attach_region_load_time_series,
    attach_reserve_memberships,
    attach_reserve_time_series,
    attach_time_series_to_generators,
    attach_time_series_to_purchasers,
)


@expose_plugin
def reeds_to_plexos(system: System, config: ReedsToPlexosConfig) -> System:
    """
    Perform the ReEDS to PLEXOS translation.

    Args:
        config: ReedsToPlexosConfig with plugin configuration.

    Returns:
        The translated PLEXOS system.
    """
    context = PluginContext(source_system=system, config=config)

    rules_path = files("r2x_reeds_to_plexos.config") / "rules.json"
    rules = Rule.from_records(json.loads(rules_path.read_text()))
    context.rules = tuple(rules)
    prepare_generator_ramp_rates(context)

    assert context.source_system is not None, "source_system must be set"
    tmp_ts_dir = context.source_system.get_time_series_directory()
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
    attach_reserve_memberships(context)
    attach_reserve_time_series(context)
    attach_time_series_to_generators(context)
    attach_region_load_time_series(context)
    attach_time_series_to_purchasers(context)
    if config.use_fuel_objects:
        from r2x_plexos.models import PLEXOSFuel
        from r2x_plexos.utils_mappings import PLEXOS_TYPE_MAP_INVERTED

        if PLEXOSFuel not in PLEXOS_TYPE_MAP_INVERTED:
            raise ValueError(
                "use_fuel_objects requires an r2x-plexos exporter with Fuel support; "
                "upgrade r2x-plexos or disable use_fuel_objects."
            )
        attach_fuels_to_generators(context)

    return context.target_system
