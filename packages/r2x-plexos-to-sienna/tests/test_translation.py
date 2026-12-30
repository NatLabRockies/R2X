"""End-to-end tests for the plexos_to_sienna translation entry point."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

import numpy as np
import pytest
from infrasys import SingleTimeSeries
from infrasys.normalization import NormalizationByValue
from loguru import logger
from plexosdb import CollectionEnum
from r2x_plexos import PLEXOSParser, set_scenario_priority
from r2x_plexos.models import (
    PLEXOSBattery,
    PLEXOSGenerator,
    PLEXOSInterface,
    PLEXOSLine,
    PLEXOSMembership,
    PLEXOSNode,
    PLEXOSPurchaser,
    PLEXOSRegion,
    PLEXOSReserve,
    PLEXOSStorage,
    PLEXOSTransformer,
    PLEXOSZone,
)
from r2x_plexos.models.context import get_scenario_priority
from r2x_plexos_to_sienna import utils as plexos_utils
from r2x_plexos_to_sienna.plugin_config import PlexosToSiennaConfig
from r2x_plexos_to_sienna.translation import plexos_to_sienna
from r2x_sienna.models import (
    ACBus,
    Area,
    EnergyReservoirStorage,
    HydroDispatch,
    HydroReservoir,
    HydroTurbine,
    Line,
    LoadZone,
    MonitoredLine,
    PowerLoad,
    RenewableDispatch,
    RenewableNonDispatch,
    SynchronousCondenser,
    ThermalMultiStart,
    ThermalStandard,
    Transformer2W,
    TransmissionInterface,
    TwoTerminalGenericHVDCLine,
    VariableReserve,
)

from r2x_core import System


def _build_source_system(node_name: str = "NODE1"):
    """Build a minimal PLEXOS source system with topology and components."""
    source = System(name="plexos-source", auto_add_composed_components=True)

    node = PLEXOSNode(name=node_name, voltage=115.0, is_slack_bus=0)
    source.add_component(node)

    region = PLEXOSRegion(name="REGION1", load=200.0)
    source.add_component(region)

    zone = PLEXOSZone(name="ZONE1")
    source.add_component(zone)

    # Region membership on node
    mem_region = PLEXOSMembership(
        collection=CollectionEnum.Region,
        parent_object=node,
        child_object=region,
    )
    source.add_supplemental_attribute(region, mem_region)
    source.add_supplemental_attribute(node, mem_region)

    # Generator with node membership
    gen = PLEXOSGenerator(name="GEN1", category="gas-cc", max_capacity=100.0, units=1)
    source.add_component(gen)
    mem_gen = PLEXOSMembership(collection=CollectionEnum.Nodes, parent_object=gen, child_object=node)
    source.add_supplemental_attribute(gen, mem_gen)
    source.add_supplemental_attribute(node, mem_gen)

    # Battery with node membership
    battery = PLEXOSBattery(name="BAT1", category="battery", initial_soc=0.5)
    source.add_component(battery)
    mem_bat = PLEXOSMembership(collection=CollectionEnum.Nodes, parent_object=battery, child_object=node)
    source.add_supplemental_attribute(battery, mem_bat)
    source.add_supplemental_attribute(node, mem_bat)

    # Reserve
    reserve = PLEXOSReserve(name="SPIN1", timeframe=300.0, duration=3600.0)
    source.add_component(reserve)

    # Interface
    interface = PLEXOSInterface(name="IF1", min_flow=-200.0, max_flow=200.0)
    source.add_component(interface)

    return source


def test_plexos_to_sienna_returns_system():
    source = _build_source_system()
    config = PlexosToSiennaConfig()
    result = plexos_to_sienna(source, config=config)

    assert isinstance(result, System)
    assert result.name == "Sienna"


def test_plexos_to_sienna_persists_supplemental_attributes(tmp_path):
    result = plexos_to_sienna(_build_source_system(), config=PlexosToSiennaConfig())
    result.to_json(tmp_path / "system.json")

    loaded = System.from_json(tmp_path / "system.json")
    assert loaded.get_num_supplemental_attributes() == result.get_num_supplemental_attributes()


def test_plexos_to_sienna_warns_once_with_fallback_category_counts(caplog: pytest.LogCaptureFixture):
    source = _build_source_system()
    generator = next(source.get_components(PLEXOSGenerator))
    generator.category = "-"
    source.add_component(PLEXOSGenerator(name="GEN2", category="-", max_capacity=100.0, units=1))
    source.add_component(PLEXOSGenerator(name="GEN3", category="unknown", max_capacity=100.0, units=1))
    with caplog.at_level(logging.WARNING, logger="r2x_plexos_to_sienna.translation"):
        plexos_to_sienna(source, config=PlexosToSiennaConfig())

    warnings = [
        record.getMessage()
        for record in caplog.records
        if record.name == "r2x_plexos_to_sienna.translation" and record.levelno >= logging.WARNING
    ]
    assert len(warnings) == 1
    assert "'-' (2 generators)" in warnings[0]
    assert "'unknown' (1 generator)" in warnings[0]


def test_plexos_to_sienna_translates_zone():
    source = _build_source_system()
    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    zones = list(result.get_components(LoadZone))
    assert len(zones) == 1
    assert zones[0].name == "ZONE1"


def test_plexos_to_sienna_translates_node_to_bus():
    source = _build_source_system(node_name="NODE_0_123456")
    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    buses = list(result.get_components(ACBus))
    assert any(b.name == "NODE_0_123456" for b in buses)

    bus = next(b for b in buses if b.name == "NODE_0_123456")
    assert bus.number == 123456
    assert bus.base_voltage.magnitude == 115.0
    assert bus.area is result.get_component(Area, "REGION1")


@pytest.mark.parametrize(
    ("voltage", "magnitude", "expected_base", "expected_magnitude"),
    [
        (345.0, 1.03, 345.0, 1.03),
        (115.0, None, 115.0, 1.0),
        (115.0, 0.0, 115.0, 0.0),
    ],
)
def test_plexos_node_voltage_units(voltage, magnitude, expected_base, expected_magnitude):
    kwargs = {"name": "NODE", "voltage": voltage}
    if magnitude is not None:
        kwargs["ac_voltage_magnitude"] = magnitude
    source = System(name="source", auto_add_composed_components=True)
    source.add_component(PLEXOSNode(**kwargs))

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig(fallback_base_voltage_kv=230.0))

    bus = result.get_component(ACBus, "NODE")
    assert bus.magnitude == pytest.approx(expected_magnitude)
    assert bus.base_voltage.magnitude == pytest.approx(expected_base)


@pytest.mark.parametrize("voltage", [0.0, float("inf")])
def test_plexos_node_missing_base_voltage_requires_explicit_fallback(voltage):
    source = System(name="source", auto_add_composed_components=True)
    source.add_component(PLEXOSNode(name="NODE", voltage=voltage))

    with pytest.raises(ValueError, match=r"NODE.*fallback_base_voltage_kv"):
        plexos_to_sienna(source, config=PlexosToSiennaConfig())


@pytest.mark.parametrize("fallback", [0.0, -1.0, float("inf"), float("nan")])
def test_invalid_base_voltage_fallback_is_rejected(fallback):
    with pytest.raises(ValueError):
        PlexosToSiennaConfig(fallback_base_voltage_kv=fallback)


@pytest.mark.parametrize("first_voltage", [0.0, 115.0])
def test_line_nodes_use_explicit_base_voltage_fallback(first_voltage, caplog):
    source = System(name="source", auto_add_composed_components=True)
    nodes = (
        PLEXOSNode(name="NODE1", voltage=first_voltage),
        PLEXOSNode(name="NODE2", voltage=0.0, ac_voltage_magnitude=1.03),
    )
    line = PLEXOSLine(name="LINE1", resistance=0.01, reactance=0.1)
    for node in nodes:
        source.add_component(node)
    source.add_component(line)
    for collection, node in zip((CollectionEnum.NodeFrom, CollectionEnum.NodeTo), nodes, strict=True):
        source.add_supplemental_attribute(
            line, PLEXOSMembership(collection=collection, parent_object=line, child_object=node)
        )

    missing_node = "NODE1" if first_voltage == 0.0 else "NODE2"
    with pytest.raises(ValueError, match=rf"{missing_node}.*fallback_base_voltage_kv"):
        plexos_to_sienna(source, config=PlexosToSiennaConfig())

    with caplog.at_level(logging.WARNING, logger="r2x_plexos_to_sienna.utils"):
        result = plexos_to_sienna(source, config=PlexosToSiennaConfig(fallback_base_voltage_kv=115.0))

    branch = result.get_component(Line, "LINE1")
    assert branch.arc.from_to.base_voltage.magnitude == 115.0
    assert branch.arc.to_from.base_voltage.magnitude == 115.0
    assert result.get_component(ACBus, "NODE2").magnitude == pytest.approx(1.03)
    assert "NODE2" in caplog.text and "115.0 kV" in caplog.text
    assert ("NODE1" in caplog.text) is (first_voltage == 0.0)


@pytest.mark.parametrize("magnitude", [-0.1, float("nan"), float("inf"), float("-inf")])
def test_plexos_node_invalid_voltage_magnitude(magnitude, caplog):
    source = System(name="source", auto_add_composed_components=True)
    source.add_component(PLEXOSNode(name="NODE", voltage=345.0, ac_voltage_magnitude=magnitude))

    with caplog.at_level(logging.WARNING, logger="r2x_plexos_to_sienna.getters"):
        result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    bus = result.get_component(ACBus, "NODE")
    assert bus.base_voltage.magnitude == pytest.approx(345.0)
    assert bus.magnitude is None
    assert any(
        record.name == "r2x_plexos_to_sienna.getters"
        and record.levelno == logging.WARNING
        and "NODE" in record.message
        and "magnitude" in record.message
        for record in caplog.records
    )


def test_separate_translations_assign_node_numbers_independently():
    first = plexos_to_sienna(_build_source_system("FIRST_BUS"), config=PlexosToSiennaConfig())
    second = plexos_to_sienna(_build_source_system("SECOND_BUS"), config=PlexosToSiennaConfig())

    assert first.get_component(ACBus, "FIRST_BUS").number == 100101
    assert second.get_component(ACBus, "SECOND_BUS").number == 100101


@pytest.mark.parametrize(
    ("category", "target_type"),
    [("line", Line), ("monitored-line", MonitoredLine)],
)
@pytest.mark.parametrize("units", [0, 1])
def test_plexos_line_power_fields_are_normalized(category, target_type, units):
    source = _build_source_system()
    node2 = PLEXOSNode(name="NODE_2", voltage=115.0)
    source.add_component(node2)
    line = PLEXOSLine(
        name="LINE1",
        category=category,
        fixed_flow=25.0,
        min_flow=-100.0,
        max_flow=100.0,
        resistance=0.01,
        reactance=0.1,
        units=units,
    )
    source.add_component(line)
    nodes = {node.name: node for node in source.get_components(PLEXOSNode)}
    for collection, node_name in (
        (CollectionEnum.NodeFrom, "NODE1"),
        (CollectionEnum.NodeTo, "NODE_2"),
    ):
        source.add_supplemental_attribute(
            line,
            PLEXOSMembership(
                collection=collection,
                parent_object=line,
                child_object=nodes[node_name],
            ),
        )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())
    translated = result.get_component(target_type, "LINE1")
    assert translated.available is bool(units)
    assert translated.g is not None
    assert translated.g.from_to == 0.0
    assert translated.g.to_from == 0.0
    assert translated.r == pytest.approx(0.01)
    assert translated.rating == pytest.approx(1.0)
    assert translated.active_power_flow == pytest.approx(0.25)
    if category == "monitored-line":
        assert translated.flow_limits.from_to == pytest.approx(1.0)
        assert translated.flow_limits.to_from == pytest.approx(-1.0)


@pytest.mark.parametrize(
    ("category", "target_type"),
    [
        ("gas-cc", ThermalStandard),
        ("thermal-multi-start", ThermalMultiStart),
        ("hydro-dispatch", HydroDispatch),
        ("pumped-hydro", HydroTurbine),
        ("wind-ons", RenewableDispatch),
        ("distpv", RenewableNonDispatch),
        ("synchronous-condenser", SynchronousCondenser),
    ],
)
@pytest.mark.parametrize("units", [0, 0.5, 2])
def test_plexos_generator_availability_follows_units(category, target_type, units):
    source = _build_source_system()
    generator = source.get_component(PLEXOSGenerator, "GEN1")
    generator.category = category
    generator.units = units
    source.get_component(PLEXOSNode, "NODE1").units = 0 if units == 0 else 1

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    translated = result.get_component(target_type, "GEN1")
    assert translated.available is (units > 0)
    assert translated.bus.available is (units > 0)


@pytest.mark.parametrize(
    ("category", "target_type"),
    [
        ("gas-cc", ThermalStandard),
        ("thermal-multi-start", ThermalMultiStart),
        ("hydro-dispatch", HydroDispatch),
        ("pumped-hydro", HydroTurbine),
        ("wind-ons", RenewableDispatch),
        ("distpv", RenewableNonDispatch),
        ("synchronous-condenser", SynchronousCondenser),
    ],
)
def test_online_generator_on_offline_bus_keeps_units_availability(category, target_type, caplog):
    source = _build_source_system()
    generator = source.get_component(PLEXOSGenerator, "GEN1")
    generator.category = category
    source.get_component(PLEXOSBattery, "BAT1").units = 1
    source.get_component(PLEXOSNode, "NODE1").units = 0

    with caplog.at_level(logging.WARNING, logger="r2x_plexos_to_sienna.translation"):
        result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    assert result.get_component(target_type, "GEN1").available is True
    assert result.get_component(EnergyReservoirStorage, "BAT1").available is False
    assert generator.units == 1
    assert "GEN1" not in caplog.text
    assert "BAT1" in caplog.text and "NODE1" in caplog.text


@pytest.mark.parametrize("offline_end", [CollectionEnum.NodeFrom, CollectionEnum.NodeTo])
def test_online_branches_on_offline_bus_are_disabled(offline_end, caplog):
    source = _build_source_system()
    nodes = {
        CollectionEnum.NodeFrom: source.get_component(PLEXOSNode, "NODE1"),
        CollectionEnum.NodeTo: PLEXOSNode(name="NODE_2", voltage=115.0),
    }
    source.add_component(nodes[CollectionEnum.NodeTo])
    nodes[offline_end].units = 0
    for branch in (
        PLEXOSLine(name="LINE1", resistance=0.01, reactance=0.1, units=1),
        PLEXOSTransformer(name="TRANSFORMER1", resistance=0.01, reactance=0.1, units=1),
    ):
        source.add_component(branch)
        for collection, node in nodes.items():
            source.add_supplemental_attribute(
                branch, PLEXOSMembership(collection=collection, parent_object=branch, child_object=node)
            )

    with caplog.at_level(logging.WARNING, logger="r2x_plexos_to_sienna.translation"):
        result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    for target_type, name in ((Line, "LINE1"), (Transformer2W, "TRANSFORMER1")):
        assert result.get_component(target_type, name).available is False
        assert source.get_component(PLEXOSLine if target_type is Line else PLEXOSTransformer, name).units == 1
        assert name in caplog.text
    assert nodes[offline_end].name in caplog.text


def test_load_on_offline_node_is_disabled():
    source = _build_source_system()
    node = source.get_component(PLEXOSNode, "NODE1")
    node.units = 0
    node.load = 10.0
    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())
    assert result.get_component(PowerLoad, "NODE1").available is False


def test_scenario_enabled_generator_on_offline_bus_remains_available():
    source = _build_source_system()
    source.get_component(PLEXOSNode, "NODE1").units = 0
    generator = source.get_component(PLEXOSGenerator, "GEN1")
    previous_priority = get_scenario_priority()
    try:
        set_scenario_priority({"Nodal Changes": 1})
        PLEXOSParser()._process_component_properties(
            generator,
            [
                {"property": "Units", "value": 0},
                {"property": "Units", "value": 1, "scenario_name": "Nodal Changes"},
            ],
        )
        assert generator.units == 1
        result = plexos_to_sienna(source, config=PlexosToSiennaConfig())
        assert result.get_component(ThermalStandard, "GEN1").available is True
    finally:
        set_scenario_priority(previous_priority)


def test_offline_branches_connected_to_offline_node_remain_unavailable():
    source = _build_source_system()
    offline_node = source.get_component(PLEXOSNode, "NODE1")
    offline_node.units = 0
    online_node = PLEXOSNode(name="NODE_2", voltage=115.0)
    source.add_component(online_node)
    line = PLEXOSLine(name="LINE1", resistance=0.01, reactance=0.1, units=0)
    transformer = PLEXOSTransformer(name="TRANSFORMER1", resistance=0.01, reactance=0.1, units=0)
    for branch in (line, transformer):
        source.add_component(branch)
        for collection, node in (
            (CollectionEnum.NodeFrom, offline_node),
            (CollectionEnum.NodeTo, online_node),
        ):
            source.add_supplemental_attribute(
                branch,
                PLEXOSMembership(collection=collection, parent_object=branch, child_object=node),
            )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    bus = result.get_component(ACBus, "NODE1")
    assert bus.available is False
    for target_type, name in ((Line, "LINE1"), (Transformer2W, "TRANSFORMER1")):
        translated = result.get_component(target_type, name)
        assert translated.available is False
        assert translated.arc.from_to == bus


def test_plexos_to_sienna_translates_region_to_area():
    source = _build_source_system()
    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    areas = list(result.get_components(Area))
    assert len(areas) == 1
    assert areas[0].name == "REGION1"
    assert areas[0].peak_active_power == 2.0


def test_plexos_to_sienna_translates_region_to_load(tmp_path):
    import json

    from r2x_sienna import SiennaExporter, SiennaExporterConfig

    from r2x_core import DataStore, PluginContext

    source = _build_source_system()
    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    loads = list(result.get_components(PowerLoad))
    assert len(loads) >= 1
    load = next(ld for ld in loads if ld.name == "REGION1")
    assert load.active_power.to("MW").magnitude == 200.0
    assert load.max_active_power.to("MW").magnitude == 200.0
    assert load.reactive_power.to("Mvar").magnitude == 0.0
    assert load.max_reactive_power.to("Mvar").magnitude == 0.0
    assert load.base_power.to("MVA").magnitude == 100.0
    assert load.bus is not None
    assert load.bus.name == "NODE1"

    output = tmp_path / "plexos-load.json"
    exporter = SiennaExporter()
    exporter.ctx = PluginContext(
        config=SiennaExporterConfig(output_path=str(output)),
        system=result,
        store=DataStore(path=output.parent),
    )
    assert exporter.on_export().is_ok()
    component_data = next(
        item
        for item in json.loads(output.read_text())["data"]["components"]
        if item.get("name") == "REGION1" and item["__metadata__"]["type"] == "PowerLoad"
    )
    assert component_data["active_power"] == pytest.approx(2.0)
    assert component_data["max_active_power"] == pytest.approx(2.0)
    assert component_data["reactive_power"] == pytest.approx(0.0)
    assert component_data["max_reactive_power"] == pytest.approx(0.0)
    assert component_data["base_power"] == pytest.approx(100.0)


@pytest.mark.parametrize("demand_owner", ["region", "node"])
def test_same_named_region_and_node_keep_the_correct_load_profile(tmp_path, demand_owner):
    source = _build_source_system(node_name="REGION1")
    region = source.get_component(PLEXOSRegion, "REGION1")
    node = source.get_component(PLEXOSNode, "REGION1")
    region.load = 0.0
    owner = region if demand_owner == "region" else node
    source.add_time_series(
        SingleTimeSeries(
            name="load",
            data=np.array([100.0, 200.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        owner,
        scenario="base",
    )
    if demand_owner == "node":
        source.add_time_series(
            SingleTimeSeries(
                name="load",
                data=np.array([300.0, 400.0]),
                resolution=timedelta(hours=1),
                initial_timestamp=datetime(2026, 1, 1),
            ),
            region,
            scenario="base",
        )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())
    result.to_json(tmp_path / "system.json")
    loaded = System.from_json(tmp_path / "system.json")

    loads = list(loaded.get_components(PowerLoad))
    load = next(candidate for candidate in loads if candidate.uuid == owner.uuid)
    assert load.name == "REGION1"
    assert load.uuid == owner.uuid
    assert load.bus.name == "REGION1"
    assert load.max_active_power.to("MW").magnitude == pytest.approx(200.0)
    profile = loaded.get_time_series(load, name="max_active_power", scenario="base")
    np.testing.assert_allclose(profile.data * load.max_active_power.to("MW").magnitude, [100.0, 200.0])
    if demand_owner == "node":
        assert len(loads) == 2
        region_share = next(candidate for candidate in loads if candidate.uuid != owner.uuid)
        assert region_share.bus.name == "REGION1"
        profile = loaded.get_time_series(region_share, name="max_active_power", scenario="base")
        np.testing.assert_allclose(
            profile.data * region_share.max_active_power.to("MW").magnitude, [300.0, 400.0]
        )
    else:
        assert len(loads) == 1


def test_same_named_region_and_node_distribute_region_profile(tmp_path):
    source = _build_source_system(node_name="REGION1")
    region = source.get_component(PLEXOSRegion, "REGION1")
    region.load = 0.0
    source.get_component(PLEXOSNode, "REGION1").load_participation_factor = 0.25
    node = PLEXOSNode(name="NODE2", voltage=115.0, load_participation_factor=0.75)
    source.add_component(node)
    membership = PLEXOSMembership(collection=CollectionEnum.Region, parent_object=node, child_object=region)
    source.add_supplemental_attribute(region, membership)
    source.add_supplemental_attribute(node, membership)
    source.add_time_series(
        SingleTimeSeries(
            name="load",
            data=np.array([100.0, 200.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        region,
    )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())
    result.to_json(tmp_path / "system.json")
    loaded = System.from_json(tmp_path / "system.json")
    loads = list(loaded.get_components(PowerLoad))
    assert len(loads) == 2
    for load in loads:
        share = {"REGION1": 0.25, "NODE2": 0.75}[load.name]
        assert load.bus.name == load.name
        profile = loaded.get_time_series(load, name="max_active_power")
        np.testing.assert_allclose(
            profile.data * load.max_active_power.to("MW").magnitude, np.array([100.0, 200.0]) * share
        )


def test_distinct_demand_sources_with_the_same_load_name_fail():
    source = _build_source_system()
    source.add_component(PLEXOSPurchaser(name="REGION1", fixed_load=10.0, max_load=10.0))

    with pytest.raises(
        ValueError, match=r"duplicate PowerLoad name 'REGION1'.*PLEXOSRegion.*PLEXOSPurchaser"
    ):
        plexos_to_sienna(source, config=PlexosToSiennaConfig())


def test_duplicate_source_load_names_fail():
    source = _build_source_system()
    source.add_component(PLEXOSPurchaser(name="PURCHASER", fixed_load=10.0))
    source.add_component(PLEXOSPurchaser(name="PURCHASER", fixed_load=20.0))

    with pytest.raises(ValueError, match="duplicate PLEXOSPurchaser name 'PURCHASER'"):
        plexos_to_sienna(source, config=PlexosToSiennaConfig())


def test_distributed_node_and_unrelated_region_with_same_name_fail():
    source = _build_source_system()
    region = PLEXOSRegion(name="MULTI", load=100.0)
    source.add_component(region)
    for name in ("REGION1", "NODE2"):
        node = PLEXOSNode(name=name, voltage=115.0, load_participation_factor=0.5)
        source.add_component(node)
        membership = PLEXOSMembership(
            collection=CollectionEnum.Region, parent_object=node, child_object=region
        )
        source.add_supplemental_attribute(region, membership)
        source.add_supplemental_attribute(node, membership)

    with pytest.raises(ValueError, match=r"duplicate PowerLoad name 'REGION1'.*PLEXOSRegion.*PLEXOSNode"):
        plexos_to_sienna(source, config=PlexosToSiennaConfig())


def test_load_selection_distinguishes_names_by_case():
    source = _build_source_system()
    source.get_component(PLEXOSNode, "NODE1").load = 25.0
    source.add_component(PLEXOSNode(name="node1", voltage=115.0))

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())
    loads = list(result.get_components(PowerLoad))
    node_load = result.get_component(PowerLoad, "NODE1")
    region_share = next(load for load in loads if load is not node_load)
    assert len(loads) == 2
    assert node_load.active_power.to("MW").magnitude == pytest.approx(25.0)
    assert region_share.active_power.to("MW").magnitude == pytest.approx(200.0)
    assert region_share.bus.name == "NODE1"


def test_plexos_node_time_series_attaches_to_node_load():
    source = _build_source_system()
    node = next(source.get_components(PLEXOSNode))
    source.add_time_series(
        SingleTimeSeries(
            name="load",
            data=np.array([10.0, 20.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        node,
    )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    bus = next(bus for bus in result.get_components(ACBus) if bus.name == node.name)
    assert result.list_time_series_keys(bus) == []

    load = result.get_component(PowerLoad, node.name)
    assert load.bus is bus
    time_series = result.list_time_series(load, name="max_active_power")
    assert len(time_series) == 1
    np.testing.assert_allclose(time_series[0].data, [0.5, 1.0])
    assert not any(candidate.name == "REGION1" for candidate in result.get_components(PowerLoad))


def test_plexos_node_profiles_remain_on_each_bus_in_multi_node_region():
    source = _build_source_system()
    region = source.get_component(PLEXOSRegion, "REGION1")
    region.load = 0.0
    second_node = PLEXOSNode(name="NODE2", voltage=115.0)
    source.add_component(second_node)
    membership = PLEXOSMembership(
        collection=CollectionEnum.Region,
        parent_object=second_node,
        child_object=region,
    )
    source.add_supplemental_attribute(region, membership)
    source.add_supplemental_attribute(second_node, membership)

    for node, values in zip(source.get_components(PLEXOSNode), ([10.0, 20.0], [5.0, 10.0]), strict=True):
        source.add_time_series(
            SingleTimeSeries(
                name="load",
                data=np.array(values),
                resolution=timedelta(hours=1),
                initial_timestamp=datetime(2026, 1, 1),
            ),
            node,
        )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    loads = {load.name: load for load in result.get_components(PowerLoad)}
    assert "REGION1" not in loads
    expected_peaks = {"NODE1": 20.0, "NODE2": 10.0}
    for node in source.get_components(PLEXOSNode):
        load = loads[node.name]
        assert load.bus is not None
        assert load.bus.name == node.name
        assert load.max_active_power.to("MW").magnitude == pytest.approx(expected_peaks[node.name])
        time_series = result.list_time_series(load, name="max_active_power")
        assert len(time_series) == 1
        np.testing.assert_allclose(time_series[0].data, [0.5, 1.0])


@pytest.mark.parametrize("owner_batch", [500, 1])
def test_multi_node_region_load_is_distributed_by_load_participation_factor(monkeypatch, owner_batch):
    from r2x_plexos_to_sienna import utils

    monkeypatch.setattr(utils, "_TIME_SERIES_OWNER_BATCH", owner_batch)
    source = _build_source_system()
    region = source.get_component(PLEXOSRegion, "REGION1")
    region.load = 0.0
    source.get_component(PLEXOSNode, "NODE1").load_participation_factor = 0.25
    second_node = PLEXOSNode(name="NODE2", voltage=115.0, load_participation_factor=0.75)
    source.add_component(second_node)
    membership = PLEXOSMembership(
        collection=CollectionEnum.Region,
        parent_object=second_node,
        child_object=region,
    )
    source.add_supplemental_attribute(region, membership)
    source.add_supplemental_attribute(second_node, membership)
    source.add_time_series(
        SingleTimeSeries(
            name="load",
            data=np.array([100.0, 200.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        region,
    )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    loads = {load.name: load for load in result.get_components(PowerLoad)}
    assert "REGION1" not in loads
    series_ids = set()
    for name, share in {"NODE1": 0.25, "NODE2": 0.75}.items():
        load = loads[name]
        assert load.bus.name == name
        assert load.max_active_power.to("MW").magnitude == pytest.approx(200.0 * share)
        time_series = result.list_time_series(load, name="max_active_power")
        assert len(time_series) == 1
        np.testing.assert_allclose(time_series[0].data, [0.5, 1.0])
        series_ids.add(time_series[0].uuid)
    assert len(series_ids) == 1


@pytest.mark.parametrize(
    ("third_lpf", "expected_shares"),
    [
        (None, {"NODE1": 0.6, "NODE2": 0.4}),
        (1.0, {"NODE1": 0.3, "NODE2": 0.2, "NODE3": 0.5}),
    ],
)
def test_multi_node_region_ignores_omitted_load_participation_factor(third_lpf, expected_shares):
    source = _build_source_system()
    region = source.get_component(PLEXOSRegion, "REGION1")
    region.load = 100.0
    first_node = source.get_component(PLEXOSNode, "NODE1")
    first_node.load_participation_factor = 0.6
    second_node = PLEXOSNode(name="NODE2", voltage=115.0, load_participation_factor=0.4)
    third_node_fields = {"load_participation_factor": third_lpf} if third_lpf is not None else {}
    third_node = PLEXOSNode(name="NODE3", voltage=115.0, **third_node_fields)
    for node in (second_node, third_node):
        source.add_component(node)
        membership = PLEXOSMembership(
            collection=CollectionEnum.Region,
            parent_object=node,
            child_object=region,
        )
        source.add_supplemental_attribute(region, membership)
        source.add_supplemental_attribute(node, membership)

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    loads = {load.name: load for load in result.get_components(PowerLoad)}
    assert "REGION1" not in loads
    assert set(loads) == set(expected_shares)
    for name, share in expected_shares.items():
        assert loads[name].active_power.to("MW").magnitude == pytest.approx(100.0 * share)


@pytest.mark.parametrize("fixed_values", ([10.0, 20.0], [0.0, 0.0]))
def test_multi_node_region_load_is_added_alongside_node_fixed_load(fixed_values):
    source = _build_source_system()
    region = source.get_component(PLEXOSRegion, "REGION1")
    region.load = 0.0
    first_node = source.get_component(PLEXOSNode, "NODE1")
    first_node.load_participation_factor = 0.5
    second_node = PLEXOSNode(name="NODE2", voltage=115.0, load_participation_factor=0.5)
    source.add_component(second_node)
    membership = PLEXOSMembership(
        collection=CollectionEnum.Region,
        parent_object=second_node,
        child_object=region,
    )
    source.add_supplemental_attribute(region, membership)
    source.add_supplemental_attribute(second_node, membership)
    source.add_time_series(
        SingleTimeSeries(
            name="load",
            data=np.array([100.0, 200.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        region,
    )
    source.add_time_series(
        SingleTimeSeries(
            name="fixed_load",
            data=np.array(fixed_values),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        first_node,
    )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    loads = list(result.get_components(PowerLoad))
    node_loads = {load.name: load for load in loads if load.name in {"NODE1", "NODE2"}}
    region_share_loads = [load for load in loads if load.name not in {"NODE1", "NODE2"}]
    assert set(node_loads) == {"NODE1", "NODE2"}
    assert len(region_share_loads) == 1
    assert region_share_loads[0].bus.name == "NODE1"

    def profile_mw(load):
        profile = result.get_time_series(load, name="max_active_power")
        return profile.data * load.max_active_power.to("MW").magnitude

    np.testing.assert_allclose(profile_mw(node_loads["NODE1"]), fixed_values)
    np.testing.assert_allclose(profile_mw(node_loads["NODE2"]), [50.0, 100.0])
    np.testing.assert_allclose(profile_mw(region_share_loads[0]), [50.0, 100.0])
    np.testing.assert_allclose(
        profile_mw(node_loads["NODE1"]) + profile_mw(node_loads["NODE2"]) + profile_mw(region_share_loads[0]),
        np.array([100.0, 200.0]) + np.array(fixed_values),
    )


def test_scalar_node_fixed_load_is_added_to_regional_load():
    source = _build_source_system()
    region = source.get_component(PLEXOSRegion, "REGION1")
    region.load = 100.0
    first_node = source.get_component(PLEXOSNode, "NODE1")
    first_node.load_participation_factor = 0.6
    first_node.fixed_load = 10.0
    second_node = PLEXOSNode(name="NODE2", voltage=115.0, load_participation_factor=0.4)
    source.add_component(second_node)
    membership = PLEXOSMembership(
        collection=CollectionEnum.Region,
        parent_object=second_node,
        child_object=region,
    )
    source.add_supplemental_attribute(region, membership)
    source.add_supplemental_attribute(second_node, membership)

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    loads = list(result.get_components(PowerLoad))
    node_loads = {load.name: load for load in loads if load.name in {"NODE1", "NODE2"}}
    region_share_loads = [load for load in loads if load.name not in {"NODE1", "NODE2"}]
    assert set(node_loads) == {"NODE1", "NODE2"}
    assert len(region_share_loads) == 1
    assert region_share_loads[0].bus.name == "NODE1"
    assert node_loads["NODE1"].active_power.to("MW").magnitude == pytest.approx(10.0)
    assert region_share_loads[0].active_power.to("MW").magnitude == pytest.approx(60.0)
    assert node_loads["NODE2"].active_power.to("MW").magnitude == pytest.approx(40.0)
    assert (
        node_loads["NODE1"].active_power.magnitude + region_share_loads[0].active_power.magnitude
    ) == pytest.approx(70.0)


def test_scalar_node_fixed_load_is_added_to_regional_profile():
    source = _build_source_system()
    region = source.get_component(PLEXOSRegion, "REGION1")
    region.load = 0.0
    first_node = source.get_component(PLEXOSNode, "NODE1")
    first_node.load_participation_factor = 0.6
    first_node.fixed_load = 10.0
    second_node = PLEXOSNode(name="NODE2", voltage=115.0, load_participation_factor=0.4)
    source.add_component(second_node)
    membership = PLEXOSMembership(
        collection=CollectionEnum.Region,
        parent_object=second_node,
        child_object=region,
    )
    source.add_supplemental_attribute(region, membership)
    source.add_supplemental_attribute(second_node, membership)
    source.add_time_series(
        SingleTimeSeries(
            name="load",
            data=np.array([100.0, 200.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        region,
    )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    loads = list(result.get_components(PowerLoad))
    node_loads = {load.name: load for load in loads if load.name in {"NODE1", "NODE2"}}
    region_share_loads = [load for load in loads if load.name not in {"NODE1", "NODE2"}]
    assert len(region_share_loads) == 1
    assert region_share_loads[0].bus.name == "NODE1"

    def profile_mw(load):
        profile = result.get_time_series(load, name="max_active_power")
        return profile.data * load.max_active_power.to("MW").magnitude

    np.testing.assert_allclose(profile_mw(node_loads["NODE1"]), [10.0, 10.0])
    np.testing.assert_allclose(profile_mw(region_share_loads[0]), [60.0, 120.0])
    np.testing.assert_allclose(profile_mw(node_loads["NODE2"]), [40.0, 80.0])
    np.testing.assert_allclose(
        profile_mw(node_loads["NODE1"]) + profile_mw(region_share_loads[0]), [70.0, 130.0]
    )


def test_scalar_region_share_gets_constant_profile_with_node_fixed_load():
    source = _build_source_system()
    region = source.get_component(PLEXOSRegion, "REGION1")
    region.load = 200.0
    first_node = source.get_component(PLEXOSNode, "NODE1")
    first_node.load_participation_factor = 0.5
    second_node = PLEXOSNode(name="NODE2", voltage=115.0, load_participation_factor=0.5)
    source.add_component(second_node)
    membership = PLEXOSMembership(
        collection=CollectionEnum.Region,
        parent_object=second_node,
        child_object=region,
    )
    source.add_supplemental_attribute(region, membership)
    source.add_supplemental_attribute(second_node, membership)
    source.add_time_series(
        SingleTimeSeries(
            name="fixed_load",
            data=np.array([10.0, 20.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        first_node,
    )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    loads = list(result.get_components(PowerLoad))
    node_loads = {load.name: load for load in loads if load.name in {"NODE1", "NODE2"}}
    region_share_loads = [load for load in loads if load.name not in {"NODE1", "NODE2"}]
    assert len(region_share_loads) == 1
    region_share = region_share_loads[0]
    assert region_share.bus.name == "NODE1"

    def profile_mw(load):
        profile = result.get_time_series(load, name="max_active_power")
        return profile.data * load.max_active_power.to("MW").magnitude

    np.testing.assert_allclose(profile_mw(node_loads["NODE1"]), [10.0, 20.0])
    np.testing.assert_allclose(profile_mw(node_loads["NODE2"]), [100.0, 100.0])
    np.testing.assert_allclose(profile_mw(region_share), [100.0, 100.0])
    np.testing.assert_allclose(
        profile_mw(node_loads["NODE1"]) + profile_mw(node_loads["NODE2"]) + profile_mw(region_share),
        [210.0, 220.0],
    )


def test_multi_node_node_scalar_demand_without_region_demand():
    source = _build_source_system()
    region = source.get_component(PLEXOSRegion, "REGION1")
    region.load = None
    first_node = source.get_component(PLEXOSNode, "NODE1")
    second_node = PLEXOSNode(name="NODE2", voltage=115.0, load=150.0)
    first_node.load = 50.0
    source.add_component(second_node)
    membership = PLEXOSMembership(
        collection=CollectionEnum.Region,
        parent_object=second_node,
        child_object=region,
    )
    source.add_supplemental_attribute(region, membership)
    source.add_supplemental_attribute(second_node, membership)

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    loads = {load.name: load for load in result.get_components(PowerLoad)}
    assert "REGION1" not in loads
    assert loads["NODE1"].active_power.to("MW").magnitude == pytest.approx(50.0)
    assert loads["NODE2"].active_power.to("MW").magnitude == pytest.approx(150.0)
    assert loads["NODE1"].bus.name == "NODE1"
    assert loads["NODE2"].bus.name == "NODE2"


def test_single_node_region_scalar_demand_is_added_to_node_scalar_load():
    source = _build_source_system()
    region = source.get_component(PLEXOSRegion, "REGION1")
    region.load = 30.0
    source.get_component(PLEXOSNode, "NODE1").load = 30.0

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    loads = list(result.get_components(PowerLoad))
    node_load = result.get_component(PowerLoad, "NODE1")
    region_share = next(load for load in loads if load is not node_load)
    assert len(loads) == 2
    assert node_load.active_power.to("MW").magnitude == pytest.approx(30.0)
    assert node_load.max_active_power.to("MW").magnitude == pytest.approx(30.0)
    assert region_share.active_power.to("MW").magnitude == pytest.approx(30.0)
    assert region_share.max_active_power.to("MW").magnitude == pytest.approx(30.0)
    assert region_share.bus.name == "NODE1"


def test_plexos_purchaser_translates_to_load_with_time_series():
    source = _build_source_system()
    node = next(source.get_components(PLEXOSNode))
    purchaser = PLEXOSPurchaser(name="PURCHASER1", units=1.0, fixed_load=75.0, max_load=100.0)
    source.add_component(purchaser)
    membership = PLEXOSMembership(
        collection=CollectionEnum.Nodes,
        parent_object=purchaser,
        child_object=node,
    )
    source.add_supplemental_attribute(purchaser, membership)
    source.add_supplemental_attribute(node, membership)
    source.add_time_series(
        SingleTimeSeries(
            name="max_active_power",
            data=np.array([70.0, 80.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        purchaser,
    )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    load = next(load for load in result.get_components(PowerLoad) if load.name == "PURCHASER1")
    assert load.available is True
    assert load.active_power.to("MW").magnitude == 75.0
    assert load.max_active_power.to("MW").magnitude == 100.0
    assert load.bus is not None
    assert load.bus.name == "NODE1"
    time_series = result.list_time_series(load, name="max_active_power")
    assert len(time_series) == 1
    np.testing.assert_allclose(time_series[0].data, [0.7, 0.8])


def test_plexos_offline_purchaser_is_unavailable():
    source = _build_source_system()
    node = next(source.get_components(PLEXOSNode))
    purchaser = PLEXOSPurchaser(name="OFFLINE_PURCHASER", units=0.0, fixed_load=75.0, max_load=100.0)
    source.add_component(purchaser)
    membership = PLEXOSMembership(
        collection=CollectionEnum.Nodes,
        parent_object=purchaser,
        child_object=node,
    )
    source.add_supplemental_attribute(purchaser, membership)
    source.add_supplemental_attribute(node, membership)

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    load = next(load for load in result.get_components(PowerLoad) if load.name == "OFFLINE_PURCHASER")
    assert load.available is False
    assert load.active_power.to("MW").magnitude == 75.0
    assert load.max_active_power.to("MW").magnitude == 100.0


def test_plexos_to_sienna_translates_generator():
    source = _build_source_system()
    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    thermals = list(result.get_components(ThermalStandard))
    assert any(t.name == "GEN1" for t in thermals)

    gen = next(t for t in thermals if t.name == "GEN1")
    assert gen.bus is not None
    assert gen.bus.name == "NODE1"
    assert gen.must_run is False


@pytest.mark.parametrize(
    ("category", "target_type"),
    [("gas-cc", ThermalStandard), ("thermal-multi-start", ThermalMultiStart)],
)
@pytest.mark.parametrize(("commit", "expected"), [(-1, False), (0, False), (1, True)])
def test_plexos_to_sienna_translates_generator_commit(category, target_type, commit, expected):
    source = _build_source_system()
    generator = next(source.get_components(PLEXOSGenerator))
    generator.category = category
    generator.commit = commit

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    assert result.get_component(target_type, "GEN1").must_run is expected


@pytest.mark.parametrize("category", ["gas-cc", "thermal-multi-start"])
def test_plexos_to_sienna_rejects_partial_commitment(category):
    source = _build_source_system()
    generator = next(source.get_components(PLEXOSGenerator))
    generator.category = category
    generator.units = 3
    generator.commit = 1

    with pytest.raises(ValueError, match=r"Partial must-run units.*GEN1"):
        plexos_to_sienna(source, config=PlexosToSiennaConfig())


def test_plexos_generator_time_series_attaches_to_sienna_generator():
    source = _build_source_system()
    generator = next(source.get_components(PLEXOSGenerator))
    source.add_time_series(
        SingleTimeSeries(
            name="active_power",
            data=np.array([10.0, 20.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        generator,
    )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    target_generator = next(gen for gen in result.get_components(ThermalStandard) if gen.name == "GEN1")
    time_series = result.list_time_series(target_generator, name="active_power")
    assert len(time_series) == 1
    np.testing.assert_array_equal(time_series[0].data, [10.0, 20.0])


@pytest.mark.parametrize(
    ("name", "values", "hours", "initial_timestamp", "expected_values"),
    [
        ("max_energy_day", [2.4, 1.2], [24, 24], datetime(2012, 1, 1), [1.0, 0.5]),
        ("max_energy_month", [74.4, 1.2], [744, 24], datetime(2012, 1, 1), [1.0, 0.5]),
        (
            "max_energy_week",
            [2.4, 1.2],
            [168, 48],
            datetime(2012, 1, 1),
            [2.4 * 1000 / (100 * 168), 1.2 * 1000 / (100 * 48)],
        ),
        ("max_energy_year", [2.4, 1.2], [24, 24], datetime(2012, 12, 31), [1.0, 0.5]),
    ],
)
def test_plexos_hydro_energy_limits_translate_to_budget(
    name,
    values,
    hours,
    initial_timestamp,
    expected_values,
):
    source = _build_source_system()
    generator = next(source.get_components(PLEXOSGenerator))
    generator.category = "hyded"
    source.add_time_series(
        SingleTimeSeries(
            name=name,
            data=np.repeat(values, hours),
            resolution=timedelta(hours=1),
            initial_timestamp=initial_timestamp,
        ),
        generator,
    )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    hydro = result.get_component(HydroDispatch, "GEN1")
    profile = result.get_time_series(hydro, name="hydro_budget")
    np.testing.assert_allclose(profile.data, np.repeat(expected_values, hours))


@pytest.mark.parametrize(
    ("category", "target_type"), [("hydro-dispatch", HydroDispatch), ("pumped-hydro", HydroTurbine)]
)
def test_plexos_hydro_vom_survives_translation_and_serialization(tmp_path, category, target_type):
    source = _build_source_system()
    generator = source.get_component(PLEXOSGenerator, "GEN1")
    generator.category = category
    generator.vom_charge = 1.02

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())
    result.to_json(tmp_path / "system.json")
    loaded = System.from_json(tmp_path / "system.json")

    cost = loaded.get_component(target_type, "GEN1").operation_cost.variable
    assert cost.value_curve.function_data.proportional_term == 0.0
    assert cost.vom_cost.function_data.proportional_term == pytest.approx(1.02)


@pytest.mark.parametrize(
    ("category", "target_type"), [("hydro-dispatch", HydroDispatch), ("pumped-hydro", HydroTurbine)]
)
@pytest.mark.parametrize("series_name", [None, "active_power", "vom_charge"])
def test_hydro_vom_time_series_warns_when_cost_is_fixed(category, target_type, series_name):
    source = _build_source_system()
    generator = source.get_component(PLEXOSGenerator, "GEN1")
    generator.category = category
    generator.vom_charge = 2.0
    if series_name:
        for horizon, values in ((2023, [2.0, 2.0]), (2024, [1.0, 2.0])):
            source.add_time_series(
                SingleTimeSeries(
                    name=series_name,
                    data=np.array(values),
                    resolution=timedelta(hours=1),
                    initial_timestamp=datetime(horizon, 1, 1),
                ),
                generator,
                horizon=horizon,
                band="1",
            )

    warnings: list[str] = []
    logger.enable("r2x_plexos_to_sienna")
    sink = logger.add(
        lambda message: warnings.append(message.record["message"]),
        level="WARNING",
        filter=lambda record: record["name"] == "r2x_plexos_to_sienna.getters",
    )
    try:
        result = plexos_to_sienna(source, config=PlexosToSiennaConfig())
    finally:
        logger.remove(sink)
        logger.disable("r2x_plexos_to_sienna")

    cost = result.get_component(target_type, "GEN1").operation_cost.variable
    assert cost.vom_cost.function_data.proportional_term == pytest.approx(2.0)
    if series_name == "vom_charge":
        assert len(warnings) == 1
        assert "GEN1" in warnings[0]
        assert "VO&M" in warnings[0]
        assert "2.0" in warnings[0]
        assert "time series" in warnings[0]
        assert "fixed" in warnings[0]
    else:
        assert warnings == []


def test_plexos_to_sienna_rejects_reservoir_initial_volume_above_maximum():
    source = _build_source_system()
    source.add_component(PLEXOSStorage(name="RES", category="head", initial_volume=2.0, max_volume=1.0))

    with pytest.raises(ValueError, match=r"RES.*initial volume.*exceeds maximum"):
        plexos_to_sienna(source, config=PlexosToSiennaConfig())


def test_plexos_nondispatchable_hydro_translates_to_fixed_output():
    source = _build_source_system()
    generator = next(source.get_components(PLEXOSGenerator))
    generator.category = "hydend"
    source.add_time_series(
        SingleTimeSeries(
            name="max_active_power",
            data=np.array([40.0, 60.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2012, 1, 1),
        ),
        generator,
    )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    hydro = result.get_component(RenewableNonDispatch, "GEN1")
    profile = result.get_time_series(hydro, name="max_active_power")
    np.testing.assert_allclose(profile.data, [0.4, 0.6])


@pytest.mark.parametrize("category", ["wind-ons", "pv"])
def test_plexos_renewable_max_active_power_is_normalized(category, monkeypatch):
    source = _build_source_system()
    generator = source.get_component(PLEXOSGenerator, "GEN1")
    generator.category = category
    generator.max_capacity = 160.9
    source_values = np.array([30.92, 36.54, 45.74])
    source.add_time_series(
        SingleTimeSeries(
            name="max_active_power",
            data=source_values,
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        generator,
    )
    scaling_calls = []
    set_scaling = plexos_utils.set_time_series_scaling_factor_multiplier

    def record_scaling(system, component, name, function_name):
        scaling_calls.append((system, component, name, function_name))
        set_scaling(system, component, name, function_name)

    monkeypatch.setattr(plexos_utils, "set_time_series_scaling_factor_multiplier", record_scaling)

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    renewable = result.get_component(RenewableDispatch, "GEN1")
    assert renewable.reactive_power_limits is None
    profile = result.get_time_series(renewable, name="max_active_power")
    (metadata,) = result.list_time_series_metadata(renewable, name="max_active_power")
    assert isinstance(metadata.normalization, NormalizationByValue)
    assert metadata.normalization.value == pytest.approx(160.9)
    np.testing.assert_allclose(profile.data_array, source_values / 160.9)
    np.testing.assert_allclose(profile.data_array * renewable.rating * renewable.base_power, source_values)
    assert result.base_power == 100.0
    assert scaling_calls == [(result, renewable, "max_active_power", "get_max_active_power")]


def test_plexos_to_sienna_translates_battery():
    source = _build_source_system()
    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    storages = list(result.get_components(EnergyReservoirStorage))
    assert any(s.name == "BAT1" for s in storages)

    bat = next(s for s in storages if s.name == "BAT1")
    assert pytest.approx(0.5) == bat.initial_storage_capacity_level
    assert bat.bus is not None
    assert bat.bus.name == "NODE1"


def test_constant_reservoir_inflow_uses_another_component_timeline():
    """EI pumped-storage reservoirs have only constant zero inflow, so no inflow profile exists."""
    source = _build_source_system()
    node = next(source.get_components(PLEXOSNode))
    source.add_time_series(
        SingleTimeSeries(
            name="load",
            data=np.array([10.0, 20.0, 15.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        node,
    )
    source.add_component(PLEXOSStorage(name="PLANT_head", category="head", natural_inflow=0.0))

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    reservoir = result.get_component(HydroReservoir, "PLANT_head")
    inflow = result.get_time_series(reservoir, name="inflow")
    assert inflow.initial_timestamp == datetime(2026, 1, 1)
    np.testing.assert_allclose(inflow.data_array, [0.0, 0.0, 0.0])


def test_plexos_hydro_natural_inflow_time_series_translates_to_inflow():
    source = _build_source_system()
    storage = PLEXOSStorage(
        name="RESERVOIR1",
        category="pumped-hydro",
        natural_inflow=5.0,
    )
    source.add_component(storage)
    source.add_time_series(
        SingleTimeSeries(
            name="natural_inflow",
            data=np.array([4.0, 6.0]),
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2026, 1, 1),
        ),
        storage,
    )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    reservoir = result.get_component(HydroReservoir, "RESERVOIR1")
    inflow_profiles = result.list_time_series(reservoir, name="inflow")
    assert len(inflow_profiles) == 1
    assert reservoir.inflow == pytest.approx(6.0)
    np.testing.assert_allclose(inflow_profiles[0].data * reservoir.inflow, [4.0, 6.0])
    assert result.list_time_series(reservoir, name="natural_inflow") == []


@pytest.mark.parametrize("units", [0, 1])
def test_plexos_hvdc_flow_limits_translate_to_sienna_base(tmp_path, units):
    source = _build_source_system()
    source.base_power = 200.0
    node2 = PLEXOSNode(name="NODE_2", voltage=115.0)
    source.add_component(node2)
    region = next(source.get_components(PLEXOSRegion))
    region_membership = PLEXOSMembership(
        collection=CollectionEnum.Region,
        parent_object=node2,
        child_object=region,
    )
    source.add_supplemental_attribute(region, region_membership)
    source.add_supplemental_attribute(node2, region_membership)
    nodes = {node.name: node for node in source.get_components(PLEXOSNode)}
    line = PLEXOSLine(
        name="HVDC1",
        category="two-terminal-generic-hvdc-line",
        fixed_flow=40.0,
        min_flow=-50.0,
        max_flow=100.0,
        units=units,
    )
    source.add_component(line)
    for collection, node_name in (
        (CollectionEnum.NodeFrom, "NODE1"),
        (CollectionEnum.NodeTo, "NODE_2"),
    ):
        source.add_supplemental_attribute(
            line,
            PLEXOSMembership(
                collection=collection,
                parent_object=line,
                child_object=nodes[node_name],
            ),
        )

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    translated = result.get_component(TwoTerminalGenericHVDCLine, "HVDC1")
    assert translated.available is bool(units)
    assert translated.active_power_flow == pytest.approx(0.4)
    assert translated.active_power_limits_from.min == pytest.approx(-0.5)
    assert translated.active_power_limits_from.max == pytest.approx(1.0)
    assert translated.active_power_limits_to.min == pytest.approx(-0.5)
    assert translated.active_power_limits_to.max == pytest.approx(1.0)
    assert translated.active_power_limits_from.min * result.base_power == pytest.approx(-50.0)
    assert translated.active_power_limits_from.max * result.base_power == pytest.approx(100.0)
    assert translated.active_power_limits_to.min * result.base_power == pytest.approx(-50.0)
    assert translated.active_power_limits_to.max * result.base_power == pytest.approx(100.0)


def test_plexos_to_sienna_translates_reserve():
    source = _build_source_system()
    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    reserves = list(result.get_components(VariableReserve))
    assert len(reserves) == 1
    assert reserves[0].name == "SPIN1"
    assert reserves[0].time_frame == 300.0


@pytest.mark.parametrize("series_name", ["requirement", "min_provision"])
def test_plexos_reserve_requirement_is_normalized(series_name, monkeypatch):
    source = _build_source_system()
    reserve = source.get_component(PLEXOSReserve, "SPIN1")
    source_profiles = {
        "base": np.array([2359.3, 2295.3]),
        "stress": np.array([4782.0, 2500.0]),
    }
    for scenario, values in source_profiles.items():
        source.add_time_series(
            SingleTimeSeries(
                name=series_name,
                data=values,
                resolution=timedelta(hours=1),
                initial_timestamp=datetime(2026, 1, 1),
            ),
            reserve,
            scenario=scenario,
        )
    scaling_calls = []
    set_scaling = plexos_utils.set_time_series_scaling_factor_multiplier

    def record_scaling(system, component, name, function_name):
        scaling_calls.append((system, component, name, function_name))
        set_scaling(system, component, name, function_name)

    monkeypatch.setattr(plexos_utils, "set_time_series_scaling_factor_multiplier", record_scaling)

    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    target_reserve = result.get_component(VariableReserve, "SPIN1")
    peak_requirement = 4782.0
    assert target_reserve.requirement == pytest.approx(peak_requirement / 100.0)
    assert result.base_power == 100.0
    for scenario, values in source_profiles.items():
        profile = result.get_time_series(target_reserve, name="requirement", scenario=scenario)
        (metadata,) = result.list_time_series_metadata(
            target_reserve,
            name="requirement",
            scenario=scenario,
        )
        assert isinstance(metadata.normalization, NormalizationByValue)
        assert metadata.normalization.value == pytest.approx(peak_requirement)
        np.testing.assert_allclose(profile.data_array, values / peak_requirement)
        np.testing.assert_allclose(
            profile.data_array * target_reserve.requirement * result.base_power,
            values,
        )
    assert scaling_calls == [(result, target_reserve, "requirement", "get_requirement")]


def test_plexos_to_sienna_translates_interface():
    source = _build_source_system()
    result = plexos_to_sienna(source, config=PlexosToSiennaConfig())

    interfaces = list(result.get_components(TransmissionInterface))
    assert len(interfaces) == 1
    assert interfaces[0].name == "IF1"
    assert interfaces[0].active_power_flow_limits.max == 2.0
    assert interfaces[0].active_power_flow_limits.min == -2.0
