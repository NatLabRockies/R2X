"""Direct getter coverage tests for ReEDS-to-PLEXOS."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from r2x_plexos.models import PLEXOSLine, PLEXOSNode, PLEXOSReserve, PLEXOSStorage, PLEXOSZone
from r2x_reeds.models import (
    FromTo_ToFrom,
    ReEDSConsumingTechnology,
    ReEDSHydroGenerator,
    ReEDSInterface,
    ReEDSRegion,
    ReEDSReserve,
    ReEDSStorage,
    ReEDSThermalGenerator,
    ReEDSTransmissionLine,
    ReEDSVariableGenerator,
)
from r2x_reeds_to_plexos import getters

from r2x_core import DataStore, PluginConfig, PluginContext, System


def make_context(tmp_path) -> PluginContext:
    config = PluginConfig(models=("r2x_reeds.models", "r2x_plexos.models", "r2x_reeds_to_plexos.getters"))
    store = DataStore(path=tmp_path)
    store.configure_upgrades(plugin_config=config)
    return PluginContext(config=config, store=store)


def setup_systems(context):
    # Source system
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    # Regions
    region = ReEDSRegion(name="R1", transmission_region="Z1")
    region2 = ReEDSRegion(name="R2", transmission_region="Z2")
    context.source_system.add_component(region)
    context.source_system.add_component(region2)

    # Zones (target)
    zone = PLEXOSZone(name="Z1")
    zone2 = PLEXOSZone(name="Z2")
    context.target_system.add_component(zone)
    context.target_system.add_component(zone2)

    # Nodes (target)
    node = PLEXOSNode(name="R1", voltage=115.0)
    node2 = PLEXOSNode(name="R2", voltage=230.0)
    context.target_system.add_component(node)
    context.target_system.add_component(node2)

    # Generators
    thermal = ReEDSThermalGenerator(
        name="GEN1",
        region=region,
        technology="coal",
        capacity=50.0,
        heat_rate=9.0,
        fuel_type="coal",
        forced_outage_rate=0.02,
        ramp_rate=1.0,
        min_stable_level=0.2,
        min_up_time=2.0,
        min_down_time=1.0,
    )
    variable = ReEDSVariableGenerator(
        name="WIND1",
        region=region,
        technology="wind-ons_1",
        capacity=30.0,
    )
    hydro = ReEDSHydroGenerator(
        name="HYDRO1",
        region=region,
        technology="hydro",
        capacity=20.0,
        is_dispatchable=False,
        ramp_rate=2.0,
    )
    storage = ReEDSStorage(
        name="BAT1",
        region=region,
        technology="battery",
        capacity=10.0,
        storage_duration=4.0,
        energy_capacity=35.0,
        fom_cost=2.0,
        vom_cost=1.0,
        round_trip_efficiency=0.0,
        capital_cost=100.0,
    )
    consuming = ReEDSConsumingTechnology(
        name="CTECH1",
        technology="h2",
        region=region,
        capacity=12.0,
        electricity_efficiency=0.4,
    )
    context.source_system.add_component(thermal)
    context.source_system.add_component(variable)
    context.source_system.add_component(hydro)
    context.source_system.add_component(storage)
    context.source_system.add_component(consuming)

    # Reserve
    reserve = ReEDSReserve(
        name="REG1",
        reserve_type="REGULATION",
        direction="Up",
        time_frame=300.0,
        duration=3600.0,
        vors=200.0,
    )
    context.source_system.add_component(reserve)
    plexos_reserve = PLEXOSReserve(name="REG1")
    context.target_system.add_component(plexos_reserve)

    # Storage in target
    plexos_storage_head = PLEXOSStorage(name="BAT1_head")
    plexos_storage_tail = PLEXOSStorage(name="BAT1_tail")
    context.target_system.add_component(plexos_storage_head)
    context.target_system.add_component(plexos_storage_tail)

    # Interface and line
    interface = ReEDSInterface(name="IFACE1", from_region=region, to_region=region2)
    context.source_system.add_component(interface)
    line = ReEDSTransmissionLine(
        name="LINE1", interface=interface, max_active_power=FromTo_ToFrom(from_to=150.0, to_from=100.0)
    )
    context.source_system.add_component(line)
    plexos_line = PLEXOSLine(name="LINE1")
    context.target_system.add_component(plexos_line)

    return {
        "region": region,
        "region2": region2,
        "zone": zone,
        "zone2": zone2,
        "node": node,
        "node2": node2,
        "thermal": thermal,
        "variable": variable,
        "hydro": hydro,
        "storage": storage,
        "consuming": consuming,
        "reserve": reserve,
        "plexos_reserve": plexos_reserve,
        "plexos_storage_head": plexos_storage_head,
        "plexos_storage_tail": plexos_storage_tail,
        "interface": interface,
        "line": line,
        "plexos_line": plexos_line,
    }


def test_basic_getters_return_values(tmp_path):
    """Invoke ReEDS-to-PLEXOS getters directly to ensure coverage and registration."""
    context = make_context(tmp_path)
    objs = setup_systems(context)

    # Region and node getters
    assert getters.region_load(objs["region"], context).unwrap() == 0.0

    # Generator getters
    assert getters.get_gen_rating(objs["thermal"], context).unwrap() == 50.0
    assert getters.load_subtracter(objs["thermal"], context).unwrap() == 0.0

    # Storage getters
    assert getters.add_head_suffix(objs["storage"], context).unwrap() == "BAT1_head"
    assert getters.add_tail_suffix(objs["storage"], context).unwrap() == "BAT1_tail"
    assert getters.storage_max_volume(objs["storage"], context).unwrap() == 0.04
    assert getters.storage_initial_volume(objs["storage"], context).unwrap() == 0.02
    assert getters.storage_natural_inflow(objs["storage"], context).unwrap() == 0.0

    # Reserve getters
    assert getters.reserve_type(objs["reserve"], context).unwrap() == 7
    assert getters.forced_outage_rate_percent(objs["thermal"], context).unwrap() == 2.0
    assert getters.maintenance_rate_percent(objs["thermal"], context).unwrap() == 0.0
    assert getters.charge_efficiency_percent(objs["storage"], context).unwrap() == 95.0
    assert getters.discharge_efficiency_percent(objs["storage"], context).unwrap() == 100.0
    assert getters.mean_time_to_repair_hours(objs["thermal"], context).unwrap() == 0.0
    assert getters.get_battery_max_soc(objs["storage"], context).unwrap() == 100.0
    assert getters.get_battery_initial_soc(objs["storage"], context).unwrap() == 50.0
    assert getters.get_battery_min_soc(objs["storage"], context).unwrap() == 0.0

    # Interface and line getters
    assert getters.interface_max_flow(objs["interface"], context).unwrap() == 100.0
    assert getters.interface_min_flow(objs["interface"], context).unwrap() == -150.0
    assert getters.get_interface_name(objs["interface"], context).unwrap() == "Z1_Z2-IFACE1"
    assert getters.line_max_flow(objs["line"], context).unwrap() == 100.0
    assert getters.line_min_flow(objs["line"], context).unwrap() == -150.0

    # Storage cost getters
    assert getters.storage_fom_cost_energy(objs["storage"], context).unwrap() == 2.0
    assert getters.storage_vom_cost_energy(objs["storage"], context).unwrap() == 1.0
    assert getters.reserve_vors_percent(objs["reserve"], context).unwrap() == 2.0
    assert getters.reserve_timeframe(objs["reserve"], context).unwrap() == 300.0
    assert getters.reserve_duration(objs["reserve"], context).unwrap() == 3600.0
    assert getters.reserve_requirement(objs["reserve"], context).unwrap() == 0.0

    # Storage energy/cost
    assert getters.storage_energy_from_duration_or_explicit(objs["storage"], context).unwrap() == 35.0
    assert getters.storage_capital_cost_power(objs["storage"], context).unwrap() == 0.1
    assert getters.storage_fom_cost_power(objs["storage"], context).unwrap() == 0.002

    # Hydro getters
    assert getters.hydro_min_flow(objs["hydro"], context).unwrap() == 0.0
    assert getters.hydro_max_energy_per_day(objs["hydro"], context).unwrap() == 1e30

    # VRE category/resource class
    assert getters.vre_category_with_resource_class(objs["variable"], context).unwrap() == "wind-ons"

    # Supply curve cost
    variable2 = ReEDSVariableGenerator(
        name="PV1",
        region=objs["region"],
        technology="pv",
        capacity=10.0,
        supply_curve_cost=123.0,
    )
    context.source_system.add_component(variable2)
    assert getters.supply_curve_cost_getter(variable2, context).unwrap() == 123.0

    # Membership and collection enums
    assert getters.reeds_membership_collection_nodes(objs["thermal"], context).unwrap().name == "Nodes"
    assert getters.reeds_membership_collection_region(objs["thermal"], context).unwrap().name == "Region"
    assert getters.reeds_membership_parent_component(objs["thermal"], context).unwrap() == objs["thermal"]

    # Membership parent/child node lookups
    assert getters.reeds_membership_region_parent_node(objs["region"], context).unwrap().name == "R1"
    assert getters.reeds_membership_node_parent_zone(objs["node"], context).unwrap().name == "Z1"
    assert (
        getters.reeds_membership_storage_child_head_storage(objs["storage"], context).unwrap().name
        == "BAT1_head"
    )
    assert (
        getters.reeds_membership_storage_child_tail_storage(objs["storage"], context).unwrap().name
        == "BAT1_tail"
    )


@pytest.mark.parametrize(
    ("attribute", "value", "expected"),
    [
        ("fom_cost", 12000.0, 12.0),
        ("fom_cost", 5000.0, 5.0),
        ("fom_cost", 0.0, 0.0),
        ("fom_cost", None, 0.0),
        ("capital_cost", 200000.0, 200.0),
        ("capital_cost", 0.0, 0.0),
        ("capital_cost", None, 0.0),
    ],
)
def test_power_cost_getters_convert_usd_per_mw_to_usd_per_kw(
    tmp_path, attribute: str, value: float | None, expected: float
):
    context = make_context(tmp_path)
    if attribute == "capital_cost":
        storage = SimpleNamespace(capital_cost=value)
        assert getters.storage_capital_cost_power(storage, context).unwrap() == expected
        return

    storage = ReEDSStorage(
        name="BAT",
        region=ReEDSRegion(name="R1"),
        technology="battery",
        capacity=10.0,
        storage_duration=4.0,
        round_trip_efficiency=0.85,
        **{attribute: value},
    )

    assert getters.storage_fom_cost_power(storage, context).unwrap() == expected
    generator = ReEDSThermalGenerator(
        name="GEN",
        region=storage.region,
        technology="gas",
        capacity=10.0,
        heat_rate=9.5,
        fuel_type="gas",
        fom_cost=value,
    )
    assert getters.generator_fom_cost_per_kw(generator, context).unwrap() == expected


def test_ramp_rate_getters_convert_fraction_per_minute_to_mw_per_minute(tmp_path):
    context = make_context(tmp_path)
    objs = setup_systems(context)

    assert getters.ramp_rate_up_mw_per_minute(objs["thermal"], context).unwrap() == 50.0
    assert getters.ramp_rate_down_mw_per_minute(objs["thermal"], context).unwrap() == 50.0
    assert getters.ramp_rate_up_mw_per_minute(objs["hydro"], context).unwrap() == 40.0
    assert getters.ramp_rate_down_mw_per_minute(objs["hydro"], context).unwrap() == 40.0


def test_ramp_rate_getters_convert_percentage_defaults_but_keep_absolute_defaults(tmp_path, monkeypatch):
    context = make_context(tmp_path)
    objs = setup_systems(context)
    objs["thermal"].ramp_rate = None

    def percentage_defaults(_technology, key):
        return {"ramp_rate_up": 0.0, "ramp_rate_down": 0.0, "max_ramp_up_percentage": 0.05}.get(key, 0.0)

    monkeypatch.setattr(getters, "_get_defaults", percentage_defaults)
    assert getters.ramp_rate_up_mw_per_minute(objs["thermal"], context).unwrap() == 50.0 * 0.05
    assert getters.ramp_rate_down_mw_per_minute(objs["thermal"], context).unwrap() == 50.0 * 0.05

    monkeypatch.setattr(
        getters,
        "_get_defaults",
        lambda _technology, key: 30.0 if key in {"ramp_rate_up", "ramp_rate_down"} else 0.0,
    )
    assert getters.ramp_rate_up_mw_per_minute(objs["thermal"], context).unwrap() == 30.0
    assert getters.ramp_rate_down_mw_per_minute(objs["thermal"], context).unwrap() == 30.0


@pytest.mark.parametrize("generator_type", [ReEDSThermalGenerator, ReEDSHydroGenerator])
@pytest.mark.parametrize("capacity", [60.0, 320.0])
@pytest.mark.parametrize("source_rate", [None, 0.08], ids=["default", "explicit"])
def test_ramp_fraction_scales_once_and_explicit_source_takes_precedence(
    tmp_path,
    monkeypatch,
    generator_type,
    capacity,
    source_rate,
):
    context = make_context(tmp_path)
    fields = (
        {"heat_rate": 9.0, "fuel_type": "gas"}
        if generator_type is ReEDSThermalGenerator
        else {
            "is_dispatchable": True,
        }
    )
    generator = generator_type(
        name="GEN",
        region=ReEDSRegion(name="p1"),
        technology="test",
        capacity=capacity,
        ramp_rate=source_rate,
        **fields,
    )
    monkeypatch.setattr(
        getters,
        "_get_defaults",
        lambda _technology, key: {"max_ramp_up_percentage": 0.05}.get(key, 0.0),
    )
    expected = capacity * (0.05 if source_rate is None else source_rate)
    assert getters.ramp_rate_up_mw_per_minute(generator, context).unwrap() == pytest.approx(expected)
    assert getters.ramp_rate_down_mw_per_minute(generator, context).unwrap() == pytest.approx(expected)


@pytest.mark.parametrize("capacity", [60.0, 320.0])
def test_absolute_directional_ramp_defaults_are_not_capacity_scaled(tmp_path, monkeypatch, capacity):
    context = make_context(tmp_path)
    generator = ReEDSThermalGenerator(
        name="GEN",
        region=ReEDSRegion(name="p1"),
        technology="test",
        capacity=capacity,
        heat_rate=9.0,
        fuel_type="gas",
    )
    monkeypatch.setattr(
        getters,
        "_get_defaults",
        lambda _technology, key: {
            "ramp_rate_up": 30.0,
            "ramp_rate_down": 20.0,
            "max_ramp_up_percentage": 0.05,
        }.get(key, 0.0),
    )
    assert getters.ramp_rate_up_mw_per_minute(generator, context).unwrap() == 30.0
    assert getters.ramp_rate_down_mw_per_minute(generator, context).unwrap() == 20.0


def test_unresolved_ramp_defaults_use_one_fraction_per_minute(tmp_path, monkeypatch):
    context = make_context(tmp_path)
    generator = ReEDSThermalGenerator(
        name="GEN",
        region=ReEDSRegion(name="p1"),
        technology="unmatched",
        capacity=320.0,
        heat_rate=9.0,
        fuel_type="gas",
    )
    monkeypatch.setattr(getters, "_get_defaults", lambda *_args: 0.0)
    assert getters.ramp_rate_up_mw_per_minute(generator, context).unwrap() == 320.0
    assert getters.ramp_rate_down_mw_per_minute(generator, context).unwrap() == 320.0


def test_gen_startup_cost_scales_default_per_mw_cost_by_capacity(tmp_path, monkeypatch):
    context = make_context(tmp_path)
    objs = setup_systems(context)
    monkeypatch.setattr(getters, "_get_defaults", lambda *_args, **_kwargs: 5.3)

    assert getters.gen_startup_cost(objs["thermal"], context).unwrap() == 265.0


def test_gen_startup_cost_scales_explicit_reeds_value_by_capacity(tmp_path):
    context = make_context(tmp_path)
    component = SimpleNamespace(technology="gas-cc", startup_cost=68.0, capacity=320.0)

    assert getters.gen_startup_cost(component, context).unwrap() == 21760.0


def test_gen_startup_cost_uses_default_capacity_when_capacity_is_missing_or_zero(tmp_path, monkeypatch):
    context = make_context(tmp_path)

    def defaults(_technology, key):
        return {"start_cost_per_MW": 5.3, "capacity_MW": 50.0}.get(key, 0.0)

    monkeypatch.setattr(getters, "_get_defaults", defaults)

    assert (
        getters.gen_startup_cost(SimpleNamespace(technology="coal", capacity=0.0), context).unwrap() == 265.0
    )
    assert getters.gen_startup_cost(SimpleNamespace(technology="coal"), context).unwrap() == 265.0


def test_get_load_participation_factor(tmp_path):
    """get_load_participation_factor always returns 1.0.

    Each ReEDSRegion maps 1:1 to a PLEXOSNode, so the node receives 100 % of
    the region load (participation factor = 1.0).  The value must be
    unconditional: it should not change based on the region's load attribute,
    whether the region has an associated node in the target system, or any
    other property.
    """
    context = make_context(tmp_path)
    objs = setup_systems(context)

    # Standard region with a matching node already in the target system.
    assert getters.get_load_participation_factor(objs["region"], context).unwrap() == 1.0

    # A second region - same expectation.
    assert getters.get_load_participation_factor(objs["region2"], context).unwrap() == 1.0

    # A minimal region with no load data: factor must still be 1.0.
    bare_region = ReEDSRegion(name="BARE")
    assert getters.get_load_participation_factor(bare_region, context).unwrap() == 1.0

    # A plain object that has nothing in common with ReEDSRegion: the getter
    # is unconditional so even unknown objects return 1.0.
    class _Dummy:
        pass

    assert getters.get_load_participation_factor(_Dummy(), context).unwrap() == 1.0


def test_line_max_flow_and_min_flow_edge_cases(tmp_path):
    from r2x_reeds_to_plexos import getters

    class DummyLimits:
        from_to = 0
        to_from = 0

    class DummyLine:
        max_active_power = None

    # No limits
    line = DummyLine()
    assert getters.line_max_flow(line, None).unwrap() == 0.0
    assert getters.line_min_flow(line, None).unwrap() == 0.0

    # With limits
    class DummyLine2:
        max_active_power = DummyLimits()

    line2 = DummyLine2()
    assert getters.line_max_flow(line2, None).unwrap() == 0.0
    assert getters.line_min_flow(line2, None).unwrap() == -0.0


def test_vre_category_with_resource_class_edge_cases(tmp_path):
    from r2x_reeds_to_plexos import getters

    class Dummy:
        name = "X"
        technology = ""

    # No technology
    dummy = Dummy()
    result = getters.vre_category_with_resource_class(dummy, None)
    assert result.is_err()


def test_getter_fallback_and_branch_paths(tmp_path, monkeypatch):
    context = make_context(tmp_path)
    objs = setup_systems(context)

    # Capacity fallback path in _get_storage_max_volume.
    storage_no_capacity = ReEDSStorage(
        name="BATX",
        region=objs["region"],
        technology="battery",
        capacity=0.0,
        storage_duration=2.0,
        round_trip_efficiency=0.9,
    )
    assert getters.storage_max_volume(storage_no_capacity, context).unwrap() == 0.02

    # Reserve type missing should use default mapping.
    class DummyReserve:
        reserve_type = None

    reserve_no_type = DummyReserve()
    assert getters.reserve_type(reserve_no_type, context).unwrap() == 1

    # Explicit initial volume branch.
    class DummyStorage:
        initial_volume = 5.0

    assert getters.storage_initial_volume(DummyStorage(), context).unwrap() == 5.0

    # ReEDSStorage branches for pump efficiency/load.
    assert getters.get_generator_pump_efficiency_percent(objs["storage"], context).unwrap() == 0.0
    assert getters.get_generator_pump_load_mw(objs["storage"], context).unwrap() == 10.0

    # Non-storage generators should return zero for pump-related getters.
    assert getters.get_generator_pump_efficiency_percent(objs["thermal"], context).unwrap() == 0.0
    assert getters.get_generator_pump_load_mw(objs["thermal"], context).unwrap() == 0.0

    # Exercise default-MTTR fallback branch that returns 24 when defaults are unavailable.
    monkeypatch.setattr(getters, "_get_defaults", lambda *_args, **_kwargs: None)
    assert getters.mean_time_to_repair_hours(objs["thermal"], context).unwrap() == 24
