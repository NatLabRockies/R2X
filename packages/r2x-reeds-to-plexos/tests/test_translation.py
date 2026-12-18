"""End-to-end tests for the reeds_to_plexos translation entry point."""

from __future__ import annotations

import pytest
from plexosdb import PlexosDB
from plexosdb.enums import ClassEnum
from r2x_plexos import PLEXOSConfig, PLEXOSExporter
from r2x_plexos.models import (
    PLEXOSBattery,
    PLEXOSGenerator,
    PLEXOSInterface,
    PLEXOSLine,
    PLEXOSMembership,
    PLEXOSNode,
    PLEXOSReserve,
)
from r2x_reeds.models import (
    FromTo_ToFrom,
    ReEDSConsumingTechnology,
    ReEDSInterface,
    ReEDSRegion,
    ReEDSReserve,
    ReEDSStorage,
    ReEDSThermalGenerator,
    ReEDSTransmissionLine,
    ReEDSVariableGenerator,
)
from r2x_reeds.models.enums import ReserveDirection, ReserveType
from r2x_reeds_to_plexos.plugin_config import ReedsToPlexosConfig
from r2x_reeds_to_plexos.translation import reeds_to_plexos

from r2x_core import PluginContext, System


def _build_source_system():
    """Build a minimal ReEDS source system with various component types."""
    source = System(name="reeds-source", auto_add_composed_components=True)

    r1 = ReEDSRegion(name="p1", transmission_region="WECC")
    r2 = ReEDSRegion(name="p2", transmission_region="WECC")
    source.add_component(r1)
    source.add_component(r2)

    gen = ReEDSThermalGenerator(
        name="gas-cc_p1",
        category="gas-cc",
        region=r1,
        technology="gas-cc",
        capacity=100.0,
        heat_rate=9.5,
        fuel_type="gas",
    )
    source.add_component(gen)

    vre = ReEDSVariableGenerator(
        name="wind_p1",
        category="wind-ons",
        region=r1,
        technology="wind-ons",
        capacity=75.0,
    )
    source.add_component(vre)

    storage = ReEDSStorage(
        name="battery_p1",
        category="battery",
        region=r1,
        technology="battery",
        capacity=50.0,
        storage_duration=4.0,
        round_trip_efficiency=0.85,
    )
    source.add_component(storage)

    iface = ReEDSInterface(name="p1_p2", from_region=r1, to_region=r2)
    source.add_component(iface)

    line = ReEDSTransmissionLine(
        name="line_p1_p2",
        interface=iface,
        max_active_power=FromTo_ToFrom(from_to=150.0, to_from=150.0),
    )
    source.add_component(line)

    reserve = ReEDSReserve(
        name="spin_up",
        reserve_type=ReserveType.SPINNING,
        direction=ReserveDirection.UP,
    )
    source.add_component(reserve)

    return source


def test_reeds_to_plexos_returns_system():
    source = _build_source_system()
    result = reeds_to_plexos(source, config=ReedsToPlexosConfig())

    assert isinstance(result, System)
    assert result.name == "PLEXOS"


def test_reeds_to_plexos_persists_supplemental_attributes(tmp_path):
    result = reeds_to_plexos(_build_source_system(), config=ReedsToPlexosConfig())
    result.to_json(tmp_path / "system.json")

    loaded = System.from_json(tmp_path / "system.json")
    assert loaded.get_num_supplemental_attributes() == result.get_num_supplemental_attributes()


def test_reeds_to_plexos_translates_region_to_node():
    source = _build_source_system()
    result = reeds_to_plexos(source, config=ReedsToPlexosConfig())

    nodes = list(result.get_components(PLEXOSNode))
    node_names = {n.name for n in nodes}
    assert "p1" in node_names
    assert "p2" in node_names


def test_reeds_to_plexos_translates_thermal_generator():
    source = _build_source_system()
    result = reeds_to_plexos(source, config=ReedsToPlexosConfig())

    generators = list(result.get_components(PLEXOSGenerator))
    gen_names = {g.name for g in generators}
    assert "gas-cc_p1" in gen_names


def test_reeds_to_plexos_translates_variable_generator():
    source = _build_source_system()
    result = reeds_to_plexos(source, config=ReedsToPlexosConfig())

    generators = list(result.get_components(PLEXOSGenerator))
    gen_names = {g.name for g in generators}
    assert "wind_p1" in gen_names


def test_reeds_to_plexos_translates_storage():
    source = _build_source_system()
    result = reeds_to_plexos(source, config=ReedsToPlexosConfig())

    batteries = list(result.get_components(PLEXOSBattery))
    assert any(b.name == "battery_p1" for b in batteries)


def test_reeds_to_plexos_translates_line():
    source = _build_source_system()
    result = reeds_to_plexos(source, config=ReedsToPlexosConfig())

    lines = list(result.get_components(PLEXOSLine))
    assert any(ln.name == "line_p1_p2" for ln in lines)


def test_reeds_to_plexos_translates_reserve():
    source = _build_source_system()
    result = reeds_to_plexos(source, config=ReedsToPlexosConfig())

    reserves = list(result.get_components(PLEXOSReserve))
    assert any(r.name == "spin_up" for r in reserves)


def test_reeds_to_plexos_preserves_assigned_reserve_memberships():
    source = _build_source_system()
    for product in (ReserveType.SPINNING, ReserveType.NON_SPINNING):
        source.add_component(
            ReEDSReserve(name=f"WECC_{product.value}", reserve_type=product, direction=ReserveDirection.UP)
        )
    wind = source.get_component(ReEDSVariableGenerator, "wind_p1")
    wind.ext["reserves"] = ["WECC_NON_SPINNING", "WECC_SPINNING"]
    source.get_component(ReEDSStorage, "battery_p1").ext["reserves"] = ["WECC_SPINNING"]

    result = reeds_to_plexos(source, config=ReedsToPlexosConfig())

    memberships = sorted(
        (membership.parent_object.name, membership.child_object.name)
        for membership in result.get_supplemental_attributes(PLEXOSMembership)
        if isinstance(membership.parent_object, PLEXOSReserve)
        and isinstance(membership.child_object, (PLEXOSGenerator, PLEXOSBattery))
    )
    assert memberships == [
        ("WECC_NON_SPINNING", "wind_p1"),
        ("WECC_SPINNING", "battery_p1"),
        ("WECC_SPINNING", "wind_p1"),
    ]


def test_reeds_to_plexos_translates_interface():
    source = _build_source_system()
    result = reeds_to_plexos(source, config=ReedsToPlexosConfig())

    interfaces = list(result.get_components(PLEXOSInterface))
    assert len(interfaces) >= 1


@pytest.mark.parametrize(("fom_cost", "expected"), [(12.5, 12.5), (None, 0.0)])
def test_consuming_technology_fom_cost_is_already_per_kw(tmp_path, fom_cost, expected):
    source = System(name="consuming-technology", auto_add_composed_components=True)
    region = ReEDSRegion(name="p1", transmission_region="WECC")
    source.add_component(region)
    source.add_component(
        ReEDSConsumingTechnology(
            name="h2-p1",
            region=region,
            technology="h2",
            capacity=50.0,
            electricity_efficiency=1.0,
            fom_cost=fom_cost,
        )
    )

    target = reeds_to_plexos(source, config=ReedsToPlexosConfig())
    generator = target.get_component(PLEXOSGenerator, "h2-p1")
    assert generator.fom_charge == expected

    if fom_cost is not None:
        exporter = PLEXOSExporter.from_context(
            PluginContext(system=target, config=PLEXOSConfig(horizon_year=2030, output_path=str(tmp_path)))
        )
        exporter.on_export().unwrap()
        database = PlexosDB.from_xml(tmp_path / "default_2030.xml")
        properties = database.get_object_properties(
            ClassEnum.Generator, generator.name, property_names="FO&M Charge"
        )
        assert len(properties) == 1
        assert float(properties[0]["value"]) == expected
        assert properties[0]["unit"] == "$/kW/yr"


def test_power_costs_convert_once_to_plexos_per_kw_units(tmp_path):
    source = System(name="power-cost-source", auto_add_composed_components=True)
    region = ReEDSRegion(name="p1", transmission_region="WECC")
    source.add_component(region)
    source.add_component(
        ReEDSThermalGenerator(
            name="thermal-p1",
            region=region,
            category="gas",
            technology="gas",
            capacity=100.0,
            heat_rate=9.5,
            fuel_type="gas",
            fom_cost=12000.0,
        )
    )
    source.add_component(
        ReEDSStorage(
            name="battery-p1",
            region=region,
            category="battery",
            technology="battery",
            capacity=50.0,
            storage_duration=4.0,
            round_trip_efficiency=0.85,
            fom_cost=5000.0,
            capital_cost=200000.0,
        )
    )

    target = reeds_to_plexos(source, config=ReedsToPlexosConfig())
    generator = next(target.get_components(PLEXOSGenerator))
    battery = next(target.get_components(PLEXOSBattery))
    assert generator.fom_charge == 12.0
    assert battery.fom_charge == 5.0
    assert battery.build_cost == 200.0

    exporter = PLEXOSExporter.from_context(
        PluginContext(
            system=target,
            config=PLEXOSConfig(horizon_year=2030, output_path=str(tmp_path)),
        )
    )
    exporter.on_export().unwrap()
    database = PlexosDB.from_xml(tmp_path / "default_2030.xml")

    generator_properties = {
        prop["property"]: prop for prop in database.get_object_properties(ClassEnum.Generator, generator.name)
    }
    assert float(generator_properties["FO&M Charge"]["value"]) == 12.0
    assert generator_properties["FO&M Charge"]["unit"] == "$/kW/yr"

    battery_properties = {
        prop["property"]: prop for prop in database.get_object_properties(ClassEnum.Battery, battery.name)
    }
    assert float(battery_properties["FO&M Charge"]["value"]) == 5.0
    assert battery_properties["FO&M Charge"]["unit"] == "$/kW/yr"
    assert float(battery_properties["Build Cost"]["value"]) == 200.0
    assert battery_properties["Build Cost"]["unit"] == "$/kW"
