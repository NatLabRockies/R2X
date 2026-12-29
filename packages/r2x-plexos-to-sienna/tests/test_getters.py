"""Direct getter coverage tests for PLEXOS-to-Sienna."""

from __future__ import annotations

import types
from typing import Any, cast

import pytest
from infrasys.exceptions import ISOperationNotAllowed
from infrasys.value_curves import AverageRateCurve
from plexosdb import CollectionEnum
from r2x_plexos.models import (
    PLEXOSBattery,
    PLEXOSGenerator,
    PLEXOSInterface,
    PLEXOSLine,
    PLEXOSMembership,
    PLEXOSNode,
    PLEXOSRegion,
    PLEXOSReserve,
    PLEXOSStorage,
    PLEXOSTransformer,
    PLEXOSZone,
)
from r2x_plexos_to_sienna import getters, utils
from r2x_plexos_to_sienna.getters import (
    get_base_voltage,
    get_device_services,
    get_gen_start_types,
    get_line_angle_limits,
    get_line_conductance,
    get_line_flow_limits,
    get_line_losses,
    get_line_susceptance,
    get_node_area,
    get_node_ext,
    get_node_number,
    get_node_zone,
    get_prime_mover_type,
    get_reserve_direction,
    get_reserve_type,
    get_trf_primary_shunt,
)
from r2x_plexos_to_sienna.utils import extract_number_from_name
from r2x_sienna.models import ACBus, Area
from r2x_sienna.models.enums import (
    ACBusTypes,
    PrimeMoversType,
    ReserveDirection,
    ReserveType,
    StorageTechs,
    ThermalFuels,
)
from r2x_sienna.models.named_tuples import MinMax
from r2x_sienna.units import ReactivePower, Voltage

from r2x_core import DataStore, PluginConfig, PluginContext, Result, System


@pytest.fixture
def node_context():
    return PluginContext(config=PluginConfig())


def test_extract_number_from_name_digits_and_dummy(node_context):
    assert extract_number_from_name("p126_OSW", node_context) == 126
    assert extract_number_from_name("bus", node_context) == 100101
    assert extract_number_from_name("bus", node_context) == 100101
    assert extract_number_from_name("anotherbus", node_context) == 100102


def test_get_node_number_with_number(node_context):
    node = cast(PLEXOSNode, types.SimpleNamespace(number=42))
    result = cast(Result[int, Any], get_node_number(node, node_context))
    assert result.value == 42


def test_get_node_number_with_name(node_context):
    node = cast(PLEXOSNode, types.SimpleNamespace(number=None, name="p123"))
    result = cast(Result[int, Any], get_node_number(node, node_context))
    assert result.value == 123


@pytest.mark.parametrize("number", [0, -1])
def test_get_node_number_ignores_nonpositive_numbers(number, node_context):
    node = cast(PLEXOSNode, types.SimpleNamespace(number=number, name="NODE_0_123456"))
    result = cast(Result[int, Any], get_node_number(node, node_context))
    assert result.value == 123456


def test_get_node_number_reserves_explicit_numbers_and_uses_next_name_group(node_context):
    first_node = cast(PLEXOSNode, types.SimpleNamespace(number=42, name="EXPLICIT"))
    duplicate_node = cast(PLEXOSNode, types.SimpleNamespace(number=42, name="NODE_42_43"))

    assert cast(Result[int, Any], get_node_number(first_node, node_context)).value == 42
    assert cast(Result[int, Any], get_node_number(duplicate_node, node_context)).value == 43
    assert cast(Result[int, Any], get_node_number(duplicate_node, node_context)).value == 43


def test_get_node_number_default(node_context):
    first_node = cast(PLEXOSNode, types.SimpleNamespace(number=None, name=None))
    second_node = cast(PLEXOSNode, types.SimpleNamespace(number=None, name=None))
    assert cast(Result[int, Any], get_node_number(first_node, node_context)).value == 100101
    assert cast(Result[int, Any], get_node_number(second_node, node_context)).value == 100102


def test_node_number_state_is_isolated_between_contexts(node_context):
    other_context = PluginContext(config=PluginConfig())
    reserved = cast(PLEXOSNode, types.SimpleNamespace(number=100101, name="reserved"))
    unnamed = cast(PLEXOSNode, types.SimpleNamespace(number=None, name=None))
    assert get_node_number(reserved, node_context).unwrap() == 100101
    assert get_node_number(unnamed, node_context).unwrap() == 100102
    assert get_node_number(unnamed, other_context).unwrap() == 100101
    assert get_node_number(reserved, other_context).unwrap() == 100102
    assert get_node_number(reserved, node_context).unwrap() == 100101


def test_target_component_lookup_uses_index_and_preserves_duplicate_order():
    first_bus = cast(ACBus, types.SimpleNamespace(name="NODE1"))
    second_bus = cast(ACBus, types.SimpleNamespace(name="NODE1"))

    class IndexedSystem:
        def get_component(self, component_type, name):
            assert component_type is ACBus
            assert name == "NODE1"
            return first_bus

        def get_components(self, component_type):
            pytest.fail("Unique indexed lookups should not scan all components")

    indexed_system = cast(System, IndexedSystem())
    assert utils._get_target_component_by_name(indexed_system, ACBus, "NODE1") is first_bus

    class DuplicateSystem:
        def get_component(self, component_type, name):
            raise ISOperationNotAllowed("duplicate component names")

        def get_components(self, component_type):
            return iter((first_bus, second_bus))

    duplicate_system = cast(System, DuplicateSystem())
    assert utils._get_target_components_by_name(duplicate_system, ACBus, "NODE1") == [
        first_bus,
        second_bus,
    ]


def test_get_base_voltage_all_branches(node_context):
    node = PLEXOSNode(name="NODE", voltage=5.0)
    result = get_base_voltage(node, node_context)
    assert result.value == 5.0
    node = PLEXOSNode(name="NODE", voltage=0.0, ac_voltage_magnitude=1.03)
    result = get_base_voltage(node, node_context)
    assert result.is_err()
    assert "fallback_base_voltage_kv" in str(result.err())


def test_get_node_area_and_zone_membership():
    # Area
    dummy_area = types.SimpleNamespace(name="A")
    dummy_target = types.SimpleNamespace(
        get_component=lambda component_type, name: dummy_area,
        get_components=lambda component_type: [dummy_area],
    )
    dummy_membership = types.SimpleNamespace(
        collection=getters.CollectionEnum.Region, child_object=types.SimpleNamespace(name="A")
    )
    node = cast(PLEXOSNode, types.SimpleNamespace(area=None))
    ctx = cast(
        PluginContext,
        types.SimpleNamespace(
            source_system=types.SimpleNamespace(
                get_supplemental_attributes_with_component=lambda c: [dummy_membership]
            ),
            target_system=dummy_target,
        ),
    )
    result = cast(Result[Any, Any], get_node_area(node, ctx))
    assert result.value == dummy_area

    # Zone
    dummy_zone = types.SimpleNamespace(name="Z")
    dummy_target = types.SimpleNamespace(
        get_component=lambda component_type, name: dummy_zone,
        get_components=lambda component_type: [dummy_zone],
    )
    dummy_membership = types.SimpleNamespace(
        collection=getters.CollectionEnum.Zone, child_object=types.SimpleNamespace(name="Z")
    )
    node = cast(PLEXOSNode, types.SimpleNamespace(zone=None))
    ctx = cast(
        PluginContext,
        types.SimpleNamespace(
            source_system=types.SimpleNamespace(
                get_supplemental_attributes_with_component=lambda c: [dummy_membership]
            ),
            target_system=dummy_target,
        ),
    )
    result = cast(Result[Any, Any], get_node_zone(node, ctx))
    assert result.value == dummy_zone


def test_get_line_conductance_and_susceptance(caplog):
    context = PluginContext(config=PluginConfig())
    with caplog.at_level("WARNING", logger="r2x_plexos_to_sienna.getters"):
        for resistance in (2.0, 0.0):
            line = PLEXOSLine(name="LINE", resistance=resistance)
            result = get_line_conductance(line, context).unwrap()
            assert result.from_to == 0.0
            assert result.to_from == 0.0
    assert sum("shunt conductance" in record.message for record in caplog.records) == 1
    # Susceptance with value
    line = cast(PLEXOSLine, types.SimpleNamespace(susceptance=3.0))
    result = cast(Result[Any, Any], get_line_susceptance(line, None))
    assert result.value.from_to == 3.0
    # Susceptance with no value
    line = cast(PLEXOSLine, types.SimpleNamespace(susceptance=0.0))
    result = cast(Result[Any, Any], get_line_susceptance(line, None))
    assert result.value.from_to == 0.0


def test_get_line_angle_limits_tuple_and_default():
    line = cast(PLEXOSLine, types.SimpleNamespace(angle_limits=(10, 20)))
    result = cast(Result[Any, Any], get_line_angle_limits(line, None)).value
    assert result.min == 10 and result.max == 20
    line = cast(PLEXOSLine, types.SimpleNamespace(angle_limits=None))
    result = cast(Result[Any, Any], get_line_angle_limits(line, None)).value
    assert result.min == -90.0 and result.max == 90.0


def test_get_line_flow_limits_with_and_without_max():
    line = cast(PLEXOSLine, types.SimpleNamespace(min_flow=-50.0, max_flow=150.0))
    result = cast(Result[Any, Any], get_line_flow_limits(line, None)).value
    assert result.from_to == 1.5 and result.to_from == -0.5
    line = cast(PLEXOSLine, types.SimpleNamespace(min_flow=-50.0, max_flow=None))
    result = cast(Result[Any, Any], get_line_flow_limits(line, None)).value
    assert result.from_to == 1.0 and result.to_from == -0.5


def test_branch_and_network_power_getters_convert_to_per_unit():
    context = cast(
        PluginContext,
        types.SimpleNamespace(target_system=types.SimpleNamespace(base_power=200.0)),
    )
    line = cast(
        PLEXOSLine,
        types.SimpleNamespace(max_flow=100.0, min_flow=-50.0, fixed_flow=40.0),
    )

    assert getters.get_line_rating(line, context).unwrap() == 0.5
    assert getters.get_line_active_power_flow(line, context).unwrap() == 0.2
    limits = getters.get_line_flow_limits(line, context).unwrap()
    assert limits.from_to == 0.5
    assert limits.to_from == -0.25

    hvdc = cast(
        PLEXOSLine,
        types.SimpleNamespace(
            min_reactive_power_from=-20.0,
            max_reactive_power_from=40.0,
            min_reactive_power_to=-10.0,
            max_reactive_power_to=30.0,
        ),
    )
    limits_from = getters.get_reactive_power_limits_from(hvdc, context).unwrap()
    limits_to = getters.get_reactive_power_limits_to(hvdc, context).unwrap()
    assert (limits_from.min, limits_from.max) == (-0.1, 0.2)
    assert (limits_to.min, limits_to.max) == (-0.05, 0.15)

    interface = cast(PLEXOSInterface, types.SimpleNamespace(min_flow=-200.0, max_flow=100.0))
    interface_limits = getters.get_interface_active_power_flow_limits(interface, context).unwrap()
    assert (interface_limits.min, interface_limits.max) == (-1.0, 0.5)

    region = cast(
        PLEXOSRegion,
        types.SimpleNamespace(load=300.0, peak_reactive_power=100.0),
    )
    assert getters.get_region_peak_active_power(region, context).unwrap() == 1.5
    assert getters.get_region_peak_reactive_power(region, context).unwrap() == 0.5

    zone = cast(
        PLEXOSZone,
        types.SimpleNamespace(peak_active_power=300.0, peak_reactive_power=100.0),
    )
    assert getters.get_zone_peak_active_power(zone, context).unwrap() == 1.5
    assert getters.get_zone_peak_reactive_power(zone, context).unwrap() == 0.5

    transformer = cast(PLEXOSTransformer, types.SimpleNamespace(rating=100.0, base_power=200.0))
    assert getters.get_trf_rating(transformer, context).unwrap() == 0.5
    assert getters.get_trf_base_power(transformer, context).unwrap() == 200.0


def test_get_line_losses_with_values():
    class V:
        values = [5.0]  # noqa: RUF012

    line = cast(PLEXOSLine, types.SimpleNamespace(losses=V()))
    result = cast(Result[float, Any], get_line_losses(line, None))
    assert result.value == 5.0
    line = cast(PLEXOSLine, types.SimpleNamespace(losses=0.0))
    result = cast(Result[float, Any], get_line_losses(line, None))
    assert result.value == 0.0


def test_get_gen_start_types():
    node = cast(PLEXOSGenerator, types.SimpleNamespace(start_type="hot"))
    result = cast(Result[int, Any], get_gen_start_types(node, None))
    assert result.value == 1
    node = cast(PLEXOSGenerator, types.SimpleNamespace(start_type="warm"))
    result = cast(Result[int, Any], get_gen_start_types(node, None))
    assert result.value == 2
    node = cast(PLEXOSGenerator, types.SimpleNamespace(start_type="cold"))
    result = cast(Result[int, Any], get_gen_start_types(node, None))
    assert result.value == 3
    node = cast(PLEXOSGenerator, types.SimpleNamespace(start_type="unknown"))
    result = cast(Result[int, Any], get_gen_start_types(node, None))
    assert result.value == 1


def test_get_prime_mover_type_default(monkeypatch):
    # Patch _get_prime_mover_type to avoid file access
    monkeypatch.setattr(getters, "_get_prime_mover_type", lambda category: "OT")
    node = cast(PLEXOSGenerator, types.SimpleNamespace(category=None))
    result = cast(Result[str, Any], get_prime_mover_type(node, None))
    assert result.value == "OT"


def test_get_reserve_type_and_direction():
    node = cast(PLEXOSReserve, types.SimpleNamespace(reserve_type="SPINNING"))
    result = cast(Result[Any, Any], get_reserve_type(node, None))
    assert result.value.name == "SPINNING"
    node = cast(PLEXOSReserve, types.SimpleNamespace(reserve_type="INVALID"))
    result = cast(Result[Any, Any], get_reserve_type(node, None))
    assert result.value.name == "SPINNING"
    node = cast(PLEXOSReserve, types.SimpleNamespace(direction="UP"))
    result = cast(Result[Any, Any], get_reserve_direction(node, None))
    assert result.value.name == "UP"
    node = cast(PLEXOSReserve, types.SimpleNamespace(direction="INVALID"))
    result = cast(Result[Any, Any], get_reserve_direction(node, None))
    assert result.value.name == "UP"


def test_get_trf_primary_shunt():
    transformer = cast(
        PLEXOSTransformer,
        types.SimpleNamespace(ac_line_charging_susceptance=2.0),
    )
    primary_shunt = cast(Result[Any, Any], get_trf_primary_shunt(transformer, None)).value
    assert primary_shunt.real == 0.0
    assert primary_shunt.imag == 2.0

    transformer = cast(PLEXOSTransformer, types.SimpleNamespace(ac_line_charging_susceptance=0.0))
    primary_shunt = cast(Result[Any, Any], get_trf_primary_shunt(transformer, None)).value
    assert primary_shunt.real == 0.0
    assert primary_shunt.imag == 0.0


def test_get_node_ext():
    node = cast(PLEXOSNode, types.SimpleNamespace(load_participation_factor=0.5))
    result = cast(Result[dict[str, Any], Any], get_node_ext(node, None)).value
    assert result["load_participation_factor"] == 0.5


def test_get_device_services_empty():
    node = cast(PLEXOSGenerator, types.SimpleNamespace())
    ctx = cast(
        PluginContext,
        types.SimpleNamespace(
            source_system=types.SimpleNamespace(get_supplemental_attributes_with_component=lambda c: []),
            target_system=types.SimpleNamespace(get_components=lambda t: []),
        ),
    )
    result = cast(Result[list[Any], Any], get_device_services(node, ctx))
    assert result.value == []


def test_get_device_services_uses_index_for_matching_reserve_uuid():
    source_reserve = types.SimpleNamespace(name="SPIN1", uuid="reserve-1")
    target_reserve = types.SimpleNamespace(name="SPIN1", uuid="reserve-1")
    membership = types.SimpleNamespace(
        collection=getters.CollectionEnum.Generators,
        parent_object=source_reserve,
    )

    class IndexedSystem:
        def get_component(self, component_type, name):
            assert component_type is getters.VariableReserve
            assert name == "SPIN1"
            return target_reserve

        def get_components(self, component_type):
            pytest.fail("Matching reserve UUID should use indexed lookup")

    ctx = cast(
        PluginContext,
        types.SimpleNamespace(
            source_system=types.SimpleNamespace(
                get_supplemental_attributes_with_component=lambda component: [membership]
            ),
            target_system=cast(System, IndexedSystem()),
        ),
    )
    component = cast(PLEXOSGenerator, types.SimpleNamespace())
    result = cast(Result[list[Any], Any], get_device_services(component, ctx))
    assert result.value == [target_reserve]


def test_node_number_getter_no_number(node_context):
    assert extract_number_from_name("bus", node_context) == 100101
    assert extract_number_from_name("anotherbus", node_context) == 100102
    assert extract_number_from_name("bus", node_context) == 100101


def make_context(tmp_path):
    config = PluginConfig(models=("r2x_plexos.models", "r2x_sienna.models", "r2x_plexos_to_sienna.getters"))
    store = DataStore(path=tmp_path)
    return PluginContext(config=config, store=store)


def test_basic_node_getters(tmp_path) -> None:
    """Test node-related getters."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    node = PLEXOSNode(name="NODE_123", voltage=115.0, is_slack_bus=0)
    context.source_system.add_component(node)

    # Test node getters
    assert getters.get_node_number(node, context).unwrap() == 123
    assert getters.get_base_voltage(node, context).unwrap() == 115.0
    assert getters.get_node_angle(node, context).unwrap() == 0.0
    assert getters.is_slack_bus(node, context).unwrap() == ACBusTypes.PQ

    # PLEXOS encodes Yes as -1; 1 is accepted for systems exported by older translators.
    for flag in (-1, 1):
        slack_node = PLEXOSNode(name="SLACK_1", is_slack_bus=flag)
        assert getters.is_slack_bus(slack_node, context).unwrap() == ACBusTypes.SLACK


def test_zone_getters(tmp_path) -> None:
    """Test zone-related getters."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    zone = PLEXOSZone(name="ZONE1")

    assert getters.get_zone_peak_active_power(zone, context).unwrap() == 0.0
    assert getters.get_zone_peak_reactive_power(zone, context).unwrap() == 0.0


def test_region_getters(tmp_path) -> None:
    """Test region-related getters for Area and PowerLoad."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    region = PLEXOSRegion(name="REGION1", load=300.0)

    # Area getters
    assert getters.get_region_peak_active_power(region, context).unwrap() == 3.0
    assert getters.get_region_peak_reactive_power(region, context).unwrap() == 0.0
    assert getters.get_region_load_response(region, context).unwrap() == 0.0

    # Load getters
    assert getters.get_load_active_power(region, context).unwrap().to("MW").magnitude == 300.0
    assert getters.get_load_reactive_power(region, context).unwrap().to("Mvar").magnitude == 0.0
    assert getters.get_load_base_power(region, context).unwrap().to("MVA").magnitude == 100.0
    assert getters.get_load_max_active_power(region, context).unwrap().to("MW").magnitude == 300.0
    assert getters.get_load_max_reactive_power(region, context).unwrap().to("Mvar").magnitude == 0.0


def test_load_reactive_power_getters_return_physical_mvar(tmp_path) -> None:
    context = make_context(tmp_path)
    region = types.SimpleNamespace(reactive_power=8.0, max_reactive_power=12.0)
    purchaser = types.SimpleNamespace(reactive_power=5.0, max_reactive_power=10.0)

    for result, expected in (
        (getters.get_load_reactive_power(region, context), 8.0),
        (getters.get_load_max_reactive_power(region, context), 12.0),
        (getters.get_purchaser_reactive_power(purchaser, context), 5.0),
        (getters.get_purchaser_max_reactive_power(purchaser, context), 10.0),
    ):
        value = result.unwrap()
        assert isinstance(value, ReactivePower)
        assert value.to("Mvar").magnitude == pytest.approx(expected)


def test_region_load_getters_default_missing_load_to_zero(tmp_path) -> None:
    """Treat a missing scalar load as zero when the source model bypassed validation."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")
    region = PLEXOSRegion.model_construct(name="REGION1", load=None)

    assert getters.get_load_active_power(region, context).unwrap().to("MW").magnitude == 0.0
    assert getters.get_load_max_active_power(region, context).unwrap().to("MW").magnitude == 0.0


def test_prune_region_loads_accepts_missing_region_load(tmp_path) -> None:
    """Do not fail when a parsed region has no scalar load value."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")
    context.source_system.add_component(PLEXOSRegion.model_construct(name="REGION1", load=None))

    utils.prune_region_loads(context)


def test_region_node_names_resolve_deserialized_membership_parents() -> None:
    """Memberships loaded from an artifact hold plain PLEXOSObject copies of their parents."""
    from r2x_plexos.models import PLEXOSObject

    system = System(name="source")
    node = PLEXOSNode(name="NODE1")
    region = PLEXOSRegion(name="REGION1")
    system.add_components(node, region)
    parent_copy = PLEXOSObject(name=node.name, uuid=node.uuid)
    membership = PLEXOSMembership(
        collection=CollectionEnum.Region, parent_object=parent_copy, child_object=region
    )
    system.add_supplemental_attribute(region, membership)

    assert utils._get_region_node_names(system, region) == {"NODE1"}


def test_load_bus_getter(tmp_path) -> None:
    """Test get_load_bus getter with membership."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    # Create node and add to source
    node = PLEXOSNode(name="NODE1", voltage=115.0)
    context.source_system.add_component(node)

    # Create region
    region = PLEXOSRegion(name="REGION1", load=100.0)
    context.source_system.add_component(region)

    # Create membership
    membership = PLEXOSMembership(
        collection=CollectionEnum.Region,
        parent_object=node,
        child_object=region,
    )
    context.source_system.add_supplemental_attribute(region, membership)

    # Create corresponding bus in target
    area = Area(name="AREA1", category="area")
    context.target_system.add_component(area)
    bus = ACBus(name="NODE1", area=area, number=1, base_voltage=Voltage(115.0, "kV"))
    context.target_system.add_component(bus)

    # Test getter
    result = getters.get_load_bus(region, context).unwrap()
    assert result is not None
    assert result.name == "NODE1"


def test_load_bus_getter_no_membership(tmp_path) -> None:
    """Test get_load_bus returns None when no membership exists."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    region = PLEXOSRegion(name="REGION1", load=100.0)
    context.source_system.add_component(region)

    result = getters.get_load_bus(region, context).unwrap()
    assert result is None


def test_generator_getters(tmp_path) -> None:
    """Test generator-related getters."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    gen = PLEXOSGenerator(
        name="GEN1",
        category="gas-cc",
        max_capacity=50.0,
        min_stable_level=10.0,
        units=1,
    )

    assert getters.get_gen_active_power(gen, context).unwrap() == 1.0
    assert getters.get_gen_reactive_power(gen, context).unwrap() == 0.0
    assert getters.get_gen_rating(gen, context).unwrap() == 1.0
    assert getters.get_gen_base_power(gen, context).unwrap() == 50.0

    battery = PLEXOSBattery(name="BAT1", max_power=25.0)
    assert getters.get_gen_base_power(battery, context).unwrap() == 25.0

    no_capacity_gen = PLEXOSGenerator(name="GEN_ZERO", category="gas-cc", max_capacity=0.0)
    for invalid_base in (None, 0.0, -1.0):
        object.__setattr__(no_capacity_gen, "base_power", invalid_base)
        assert getters.get_gen_base_power(no_capacity_gen, context).unwrap() == 100.0

    limits = getters.get_gen_active_power_limits(gen, context).unwrap()
    assert limits.min == 0.2
    assert limits.max == 1.0
    limits_mw = getters.get_gen_active_power_limits_mw(gen, context).unwrap()
    assert (limits_mw.min, limits_mw.max) == (10.0, 50.0)

    reactive_limits = getters.get_gen_reactive_power_limits(gen, context).unwrap()
    assert reactive_limits.min == 0.0
    assert reactive_limits.max == 0.0
    object.__setattr__(gen, "reactive_power_limits", MinMax(min=-20.0, max=25.0))
    assert getters.get_gen_reactive_power_limits(gen, context).unwrap() == MinMax(min=-0.4, max=0.5)
    assert getters.get_gen_reactive_power_limits_mvar(gen, context).unwrap() == MinMax(min=-20.0, max=25.0)

    assert getters.get_gen_status(gen, context).unwrap() == 1
    assert getters.get_gen_must_run(gen, context).unwrap() is False
    gen.must_run_units = 1
    assert getters.get_gen_must_run(gen, context).unwrap() is True
    assert getters.get_gen_power_factor(gen, context).unwrap() == 1.0
    assert getters.get_prime_mover_type(gen, context).unwrap() == PrimeMoversType.CC


def test_generator_must_run_partial_units(tmp_path) -> None:
    context = make_context(tmp_path)
    gen = PLEXOSGenerator(name="GEN1", units=2, must_run_units=1)

    with pytest.raises(ValueError, match="Partial must-run units"):
        getters.get_gen_must_run(gen, context)


@pytest.mark.parametrize(
    ("units", "must_run_units", "commit", "expected"),
    [
        (1, 0, -1, False),
        (1, 0, 0, False),
        (1, 0, 1, True),
        (3, 0, 3, True),
        (3, 3, -1, True),
        (3, 1, 3, True),
        (3, 3, 1, True),
        (0, 0, -1, False),
    ],
)
def test_generator_must_run_considers_commit_and_must_run_units(
    tmp_path, units, must_run_units, commit, expected
) -> None:
    gen = PLEXOSGenerator(name="GEN1", units=units, must_run_units=must_run_units, commit=commit)
    assert getters.get_gen_must_run(gen, make_context(tmp_path)).unwrap() is expected


@pytest.mark.parametrize(("must_run_units", "commit"), [(0, 1), (1, -1), (1, 2)])
def test_generator_must_run_rejects_partially_committed_units(tmp_path, must_run_units, commit) -> None:
    gen = PLEXOSGenerator(name="GEN1", units=3, must_run_units=must_run_units, commit=commit)
    with pytest.raises(ValueError, match=r"Partial must-run units.*GEN1"):
        getters.get_gen_must_run(gen, make_context(tmp_path))


def test_generator_bus_getter(tmp_path) -> None:
    """Test get_gen_bus getter with membership."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    # Create node
    node = PLEXOSNode(name="NODE1", voltage=115.0)
    context.source_system.add_component(node)

    # Create generator
    gen = PLEXOSGenerator(name="GEN1", category="gas-cc", max_capacity=100.0)
    context.source_system.add_component(gen)

    # Create membership
    membership = PLEXOSMembership(
        collection=CollectionEnum.Nodes,
        parent_object=gen,
        child_object=node,
    )
    context.source_system.add_supplemental_attribute(gen, membership)
    context.source_system.add_supplemental_attribute(node, membership)

    # Create corresponding bus in target
    area = Area(name="AREA1", category="area")
    context.target_system.add_component(area)
    bus = ACBus(name="NODE1", area=area, number=1, base_voltage=Voltage(115.0, "kV"))
    context.target_system.add_component(bus)

    # Test getter
    result = getters.get_gen_bus(gen, context).unwrap()
    assert result is not None
    assert result.name == "NODE1"


def test_generator_bus_getter_no_membership(tmp_path) -> None:
    """Test get_gen_bus returns None when no membership exists."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    gen = PLEXOSGenerator(name="GEN1", category="gas-cc", max_capacity=100.0)
    context.source_system.add_component(gen)

    result = getters.get_gen_bus(gen, context).unwrap()
    assert result is None


def test_prime_mover_type_mapping(tmp_path) -> None:
    """Test prime mover type mappings from defaults.json."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    test_cases = [
        ("gas-cc", PrimeMoversType.CC),
        ("gas-ct", PrimeMoversType.GT),
        ("coal", PrimeMoversType.ST),
        ("wind-ons", PrimeMoversType.WT),
        ("wind-ofs", PrimeMoversType.WS),
        ("upv", PrimeMoversType.PVe),
        ("distpv", PrimeMoversType.PVe),
        ("battery", PrimeMoversType.BA),
        ("hydro-dispatch", PrimeMoversType.HY),
        ("hydro-turbine", PrimeMoversType.HY),
        ("pumped-hydro", PrimeMoversType.PS),
        ("nuclear", PrimeMoversType.ST),
        ("o-g-s", PrimeMoversType.ST),
        ("biopower", PrimeMoversType.ST),
        ("caes", PrimeMoversType.CE),
        ("lfill-gas", PrimeMoversType.GT),
        ("geothermal", PrimeMoversType.BT),
        ("csp", PrimeMoversType.CP),
    ]

    for category, expected_type in test_cases:
        gen = PLEXOSGenerator(name=f"GEN_{category}", category=category, max_capacity=50.0)
        result = getters.get_prime_mover_type(gen, context).unwrap()
        assert result == expected_type, f"Category {category} should map to {expected_type}, got {result}"


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        ("gas-cc-ccs_max", PrimeMoversType.CC),
        (" GAS-CC-CCS_MAX ", PrimeMoversType.CC),
        ("beccs_max", PrimeMoversType.ST),
        ("battery_4", PrimeMoversType.BA),
        ("hydnpd", PrimeMoversType.HY),
        ("wind-ofs_12", PrimeMoversType.WS),
        ("WIND-OFS", PrimeMoversType.WS),
        ("egs_nearfield", PrimeMoversType.BT),
    ],
)
def test_prime_mover_known_technology_variants(node_context, category, expected):
    gen = PLEXOSGenerator(name="GEN", category=category, max_capacity=50.0)
    assert get_prime_mover_type(gen, node_context).unwrap() == expected


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        ("beccs_max", ThermalFuels.OTHER_BIOMASS_SOLIDS),
        (" BECCS_MAX ", ThermalFuels.OTHER_BIOMASS_SOLIDS),
        ("geohydro_pflash_1", ThermalFuels.GEOTHERMAL),
        ("egs_nearfield", ThermalFuels.GEOTHERMAL),
        ("other", ThermalFuels.OTHER),
    ],
)
def test_fuel_known_technology_variants(node_context, category, expected):
    gen = PLEXOSGenerator(name="GEN", category=category, max_capacity=50.0)
    assert getters.get_fuel_type(gen, node_context).unwrap() == expected


def test_prime_mover_type_unknown(tmp_path) -> None:
    """Test prime mover type with unknown category."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    gen = PLEXOSGenerator(name="GEN_UNKNOWN", category="unknown-type", max_capacity=50.0)
    result = getters.get_prime_mover_type(gen, context).unwrap()
    assert result == PrimeMoversType.OT  # Should default to "other"


@pytest.mark.parametrize("category", ["pv", "PV"])
def test_pv_category_getters(tmp_path, category: str) -> None:
    context = make_context(tmp_path)
    gen = PLEXOSGenerator(name="GEN_PV", category=category, max_capacity=50.0)

    assert getters.get_gen_technology_class(gen, context).unwrap() == "renewable-dispatch"
    assert getters.get_prime_mover_type(gen, context).unwrap() == PrimeMoversType.PVe


@pytest.mark.parametrize(
    ("category", "expected_family"),
    [
        # Canonical ReEDS-style slugs.
        ("gas-cc", "thermal"),
        ("coal", "thermal"),
        ("thermal-multi-start", "thermal-multi-start"),
        ("hydro-dispatch", "hydro-dispatch"),
        ("hydend", "renewable-non-dispatch"),
        ("hydund", "renewable-non-dispatch"),
        ("hydnd", "renewable-non-dispatch"),
        ("hydnpnd", "renewable-non-dispatch"),
        ("hydsnd", "renewable-non-dispatch"),
        ("pumped-hydro", "hydro-turbine"),
        ("wind-ons", "renewable-dispatch"),
        ("PV", "renewable-dispatch"),
        ("distpv", "renewable-non-dispatch"),
        ("synchronous-condenser", "synchronous-condenser"),
        # Descriptive AEMO ISP naming convention.
        ("Black Coal QLD", "thermal"),
        ("Brown Coal VIC", "thermal"),
        ("Natural Gas SA", "thermal"),
        ("Liquid Fuel VIC", "thermal"),
        ("Biomass QLD", "thermal"),
        ("Hydro TAS", "hydro-dispatch"),
        ("Wind SA", "renewable-dispatch"),
        ("Anticipated Solar NSW", "renewable-dispatch"),
        ("Distributed RooftopPV and PVNSG NSW", "renewable-non-dispatch"),
        ("New Entrant System Strength Providers", "synchronous-condenser"),
        # Unknown descriptive names default to thermal.
        ("New Entrant REZ NSW", "thermal"),
        ("", "thermal"),
    ],
)
def test_classify_generator_category(category: str, expected_family: str) -> None:
    """Generator categories classify to the expected Sienna technology family."""
    assert utils._classify_generator_category(category) == expected_family


def test_storage_getters(tmp_path) -> None:
    """Test storage-related getters."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    battery = PLEXOSBattery(
        name="BATT1",
        category="battery",
        initial_soc=0.5,
        max_power=25.0,
        capacity=100.0,
    )

    assert getters.get_initial_storage_capacity_level(battery, context).unwrap() == 0.5
    assert getters.get_storage_capacity(battery, context).unwrap() == 4.0
    assert getters.get_gen_rating(battery, context).unwrap() == 1.0

    level_limits = getters.get_storage_level_limits(battery, context).unwrap()
    assert level_limits.min == 0.0
    assert level_limits.max == 1.0  # battery fraction convention

    # MW: the unit-annotated Sienna fields convert to the device base on assignment.
    charge_limits = getters.get_storage_charge_power_limits(battery, context).unwrap()
    assert charge_limits.max == 25.0

    discharge_limits = getters.get_storage_discharge_power_limits(battery, context).unwrap()
    assert discharge_limits.max == 25.0

    efficiency = getters.get_storage_efficiency(battery, context).unwrap()
    assert efficiency.input == pytest.approx(0.7)  # charge_efficiency=70 / 100
    assert efficiency.output == pytest.approx(1.0)  # discharge_efficiency=100 / 100

    assert getters.get_storage_technology_type(battery, context).unwrap() == StorageTechs.OTHER_CHEM
    assert getters.get_storage_conversion_factor(battery, context).unwrap() == 1.0


def test_storage_bus_getter(tmp_path) -> None:
    """Test get_gen_bus getter with membership."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    # Create node
    node = PLEXOSNode(name="NODE1", voltage=115.0)
    context.source_system.add_component(node)

    # Create battery
    battery = PLEXOSBattery(name="BATT1", category="battery", initial_soc=0.5)
    context.source_system.add_component(battery)

    # Create membership
    membership = PLEXOSMembership(
        collection=CollectionEnum.Nodes,
        parent_object=battery,
        child_object=node,
    )
    context.source_system.add_supplemental_attribute(battery, membership)
    context.source_system.add_supplemental_attribute(node, membership)

    # Create corresponding bus in target
    area = Area(name="AREA1", category="area")
    context.target_system.add_component(area)
    bus = ACBus(name="NODE1", area=area, number=1, base_voltage=Voltage(115.0, "kV"))
    context.target_system.add_component(bus)

    # Test getter
    result = getters.get_gen_bus(battery, context).unwrap()
    assert result is not None
    assert result.name == "NODE1"


def test_hydro_storage_getters(tmp_path) -> None:
    """Test hydro storage getters."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    storage = PLEXOSStorage(
        name="HYDRO_RES",
        initial_volume=500.0,
        max_volume=1000.0,
        min_volume=100.0,
    )

    assert getters.get_storage_capacity(storage, context).unwrap() == 1000.0
    assert getters.get_initial_storage_capacity_level(storage, context).unwrap() == 0.0

    limits = getters.get_storage_level_limits(storage, context).unwrap()
    assert limits.min == 100_000.0
    assert limits.max == 1_000_000.0


@pytest.mark.parametrize(
    ("initial_volume", "max_volume", "expected"),
    [(0.0, 0.0, 0.0), (0.0, 10.0, 0.0), (5.0, 10.0, 0.5), (10.0, 10.0, 1.0)],
)
def test_hydro_initial_level_is_fraction_of_maximum(tmp_path, initial_volume, max_volume, expected):
    storage = PLEXOSStorage(name="RES", initial_volume=initial_volume, max_volume=max_volume)
    assert getters.get_reservoir_initial_level(storage, make_context(tmp_path)).unwrap() == pytest.approx(
        expected
    )


@pytest.mark.parametrize(
    ("initial_volume", "max_volume"), [(1.0, 0.0), (11.0, 10.0), (0.0, float("inf")), (float("inf"), 10.0)]
)
def test_hydro_initial_level_rejects_invalid_volume(tmp_path, initial_volume, max_volume):
    storage = PLEXOSStorage(name="RES", initial_volume=initial_volume, max_volume=max_volume)
    with pytest.raises(ValueError, match=r"RES.*initial volume"):
        getters.get_reservoir_initial_level(storage, make_context(tmp_path))


@pytest.mark.parametrize("percent", [25.0, 80.0, 100.0])
def test_pump_turbine_round_trip_efficiency(tmp_path, percent):
    generator = PLEXOSGenerator(name="PUMP", pump_efficiency=percent)
    efficiency = getters.get_pump_turbine_efficiency(generator, make_context(tmp_path)).unwrap()
    assert efficiency.pump == pytest.approx(efficiency.turbine)
    assert efficiency.pump * efficiency.turbine == pytest.approx(percent / 100.0)


@pytest.mark.parametrize("percent", [0.0, 101.0, float("inf")])
def test_pump_turbine_rejects_invalid_efficiency(tmp_path, percent):
    generator = PLEXOSGenerator(name="PUMP", pump_efficiency=percent)
    with pytest.raises(ValueError, match=r"Pump efficiency.*PUMP"):
        getters.get_pump_turbine_efficiency(generator, make_context(tmp_path))


@pytest.mark.parametrize("vom", [0.0, 0.38, 1.02, -0.5])
def test_hydro_operation_cost_uses_vom_without_placeholder(tmp_path, vom):
    generator = PLEXOSGenerator(name="HYDRO", vom_charge=vom)
    cost = getters.get_hydro_gen_operation_cost(generator, make_context(tmp_path)).unwrap()
    assert cost.variable.value_curve.function_data.proportional_term == 0.0
    assert cost.variable.vom_cost.function_data.proportional_term == pytest.approx(vom)
    assert cost.variable.power_units == "NATURAL_UNITS"


def test_line_getters(tmp_path) -> None:
    """Test line-related getters."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    # Create nodes and buses
    node1 = PLEXOSNode(name="NODE1", voltage=115.0)
    node2 = PLEXOSNode(name="NODE2", voltage=115.0)
    context.source_system.add_component(node1)
    context.source_system.add_component(node2)

    area = Area(name="AREA1", category="area")
    context.target_system.add_component(area)

    bus1 = ACBus(name="NODE1", area=area, number=1, base_voltage=Voltage(115.0, "kV"))
    bus2 = ACBus(name="NODE2", area=area, number=2, base_voltage=Voltage(115.0, "kV"))
    context.target_system.add_component(bus1)
    context.target_system.add_component(bus2)

    line = PLEXOSLine(
        name="LINE1",
        max_flow=100.0,
        min_flow=-100.0,
        resistance=0.01,
        reactance=0.1,
        susceptance=0.001,
    )

    # Test basic line getters
    assert getters.get_reactive_power_flow(line, context).unwrap() == 0.0

    angle_limits = getters.get_line_angle_limits(line, context).unwrap()
    assert angle_limits.min == -90.0
    assert angle_limits.max == 90.0

    flow_limits = getters.get_line_flow_limits(line, context).unwrap()
    assert flow_limits.from_to == 1.0
    assert flow_limits.to_from == -1.0

    susceptance = getters.get_line_susceptance(line, context).unwrap()
    assert susceptance.from_to == 0.001


def test_line_arc_getter(tmp_path) -> None:
    """Test get_line_arc getter."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    # Create nodes
    node1 = PLEXOSNode(name="NODE1", voltage=115.0)
    node2 = PLEXOSNode(name="NODE2", voltage=115.0)
    context.source_system.add_component(node1)
    context.source_system.add_component(node2)

    # Create line
    line = PLEXOSLine(name="LINE1", resistance=0.01, reactance=0.1)
    context.source_system.add_component(line)

    # Create membership relationships for line nodes
    membership_from = PLEXOSMembership(
        collection=CollectionEnum.NodeFrom,
        parent_object=line,
        child_object=node1,
    )
    context.source_system.add_supplemental_attribute(line, membership_from)

    membership_to = PLEXOSMembership(
        collection=CollectionEnum.NodeTo,
        parent_object=line,
        child_object=node2,
    )
    context.source_system.add_supplemental_attribute(line, membership_to)

    # Create buses in target
    area = Area(name="AREA1", category="area")
    context.target_system.add_component(area)
    bus1 = ACBus(name="NODE1", area=area, number=1, base_voltage=Voltage(115.0, "kV"))
    bus2 = ACBus(name="NODE2", area=area, number=2, base_voltage=Voltage(115.0, "kV"))
    context.target_system.add_component(bus1)
    context.target_system.add_component(bus2)

    # Test getter
    arc = getters.get_line_arc(line, context).unwrap()
    assert arc is not None
    assert arc.from_to.name == "NODE1"
    assert arc.to_from.name == "NODE2"


def test_reserve_getters(tmp_path) -> None:
    """Test reserve-related getters."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    reserve = PLEXOSReserve(
        name="SPIN_RES",
        timeframe=300.0,
        duration=3600.0,
    )

    assert getters.get_reserve_type(reserve, context).unwrap() == ReserveType.SPINNING
    assert getters.get_reserve_direction(reserve, context).unwrap() == ReserveDirection.UP
    assert getters.get_reserve_requirement(reserve, context).unwrap() == 0.0
    assert getters.get_reserve_time_frame(reserve, context).unwrap() == 300.0
    assert getters.get_reserve_sustained_time(reserve, context).unwrap() == 3600.0
    assert getters.get_reserve_max_participation_factor(reserve, context).unwrap() == 1.0
    assert getters.get_reserve_max_output_fraction(reserve, context).unwrap() == 1.0
    assert getters.get_reserve_deployed_fraction(reserve, context).unwrap() == 1.0


def test_reserve_type_mapping(tmp_path) -> None:
    """Test reserve type mappings."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    # Test default behavior when reserve_type is not set
    reserve = PLEXOSReserve(name="RES_DEFAULT")
    result = getters.get_reserve_type(reserve, context).unwrap()
    assert result == ReserveType.SPINNING  # Default value


def test_reserve_direction_mapping(tmp_path) -> None:
    """Test reserve direction mappings."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    # Test default behavior when direction is not set
    reserve = PLEXOSReserve(name="RES_DEFAULT")
    result = getters.get_reserve_direction(reserve, context).unwrap()
    assert result == ReserveDirection.UP  # Default value


def test_interface_getters(tmp_path) -> None:
    """Test interface-related getters."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    interface = PLEXOSInterface(
        name="IFACE1",
        min_flow=-200.0,
        max_flow=200.0,
    )

    flow_limits = getters.get_interface_active_power_flow_limits(interface, context).unwrap()
    assert flow_limits.min == -2.0
    assert flow_limits.max == 2.0


def test_transformer_getters(tmp_path) -> None:
    """Test transformer-related getters."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    transformer = PLEXOSTransformer(
        name="XFMR1",
        rating=100.0,
        reactance=0.1,
        resistance=0.01,
        ac_line_charging_susceptance=0.025,
    )

    assert getters.get_trf_active_power_flow(transformer, context).unwrap() == 0.0
    assert getters.get_trf_reactive_power_flow(transformer, context).unwrap() == 0.0
    assert getters.get_trf_base_power(transformer, context).unwrap() == 100.0
    primary_shunt = getters.get_trf_primary_shunt(transformer, context).unwrap()
    assert primary_shunt.real == 0.0
    assert primary_shunt.imag == 0.025


def test_transformer_arc_getter(tmp_path) -> None:
    """Test get_transformer_arc getter."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    # Create nodes
    node1 = PLEXOSNode(name="NODE1", voltage=115.0)
    node2 = PLEXOSNode(name="NODE2", voltage=230.0)
    context.source_system.add_component(node1)
    context.source_system.add_component(node2)

    # Create transformer
    xfmr = PLEXOSTransformer(name="XFMR1", resistance=0.01, reactance=0.1)
    context.source_system.add_component(xfmr)

    # Create membership relationships for transformer nodes
    membership_from = PLEXOSMembership(
        collection=CollectionEnum.NodeFrom,
        parent_object=xfmr,
        child_object=node1,
    )
    context.source_system.add_supplemental_attribute(xfmr, membership_from)

    membership_to = PLEXOSMembership(
        collection=CollectionEnum.NodeTo,
        parent_object=xfmr,
        child_object=node2,
    )
    context.source_system.add_supplemental_attribute(xfmr, membership_to)

    # Create buses in target
    area = Area(name="AREA1", category="area")
    context.target_system.add_component(area)
    bus1 = ACBus(name="NODE1", area=area, number=1, base_voltage=Voltage(115.0, "kV"))
    bus2 = ACBus(name="NODE2", area=area, number=2, base_voltage=Voltage(230.0, "kV"))
    context.target_system.add_component(bus1)
    context.target_system.add_component(bus2)

    # Test that line-arc lookup also handles transformer memberships.
    arc = getters.get_line_arc(xfmr, context).unwrap()
    assert arc is not None
    assert arc.from_to.name == "NODE1"
    assert arc.to_from.name == "NODE2"


def test_operation_cost_getters(tmp_path) -> None:
    """Test operation cost getter functions return proper objects."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    gen = PLEXOSGenerator(name="GEN1", category="gas-cc", max_capacity=100.0)

    # Test thermal operation cost
    thermal_cost = getters.get_thermal_operation_cost(gen, context).unwrap()
    assert thermal_cost is not None
    assert thermal_cost.fixed == 0.0

    banded_gen = PLEXOSGenerator(
        name="GEN_BANDED",
        category="gas-cc",
        max_capacity=100.0,
        min_stable_level=10.0,
        heat_rate=[{"band": 1, "value": 43.247}, {"band": 2, "value": 26.6958}],
    )
    banded_cost = getters.get_thermal_operation_cost(banded_gen, context).unwrap()
    assert banded_cost.variable is not None
    curve = banded_cost.variable.value_curve
    assert isinstance(curve, AverageRateCurve)
    assert curve.function_data.x_coords == [10.0, 55.0, 100.0]
    assert curve.function_data.y_coords == [43.247, 26.6958]
    assert curve.initial_input == pytest.approx(432.47)

    # Test hydro operation cost
    hydro_cost = getters.get_hydro_gen_operation_cost(gen, context).unwrap()
    assert hydro_cost is not None
    assert hydro_cost.fixed == 0.0

    # Test renewable operation cost
    renewable_cost = getters.get_renewable_operation_cost(gen, context).unwrap()
    assert renewable_cost is not None
    assert renewable_cost.fixed == 0.0


def test_operation_cost_uses_load_points_matched_by_heat_rate_band(tmp_path) -> None:
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    gen = PLEXOSGenerator(
        name="GEN_BANDED",
        category="gas-cc",
        max_capacity=100.0,
        min_stable_level=10.0,
        heat_rate=[{"band": 2, "value": 26.6958}, {"band": 1, "value": 43.247}],
        load_point=[{"band": 2, "value": 100.0}, {"band": 1, "value": 40.0}],
    )
    curve = getters.get_thermal_operation_cost(gen, context).unwrap().variable.value_curve

    assert isinstance(curve, AverageRateCurve)
    assert curve.function_data.x_coords == [10.0, 40.0, 100.0]
    assert curve.function_data.y_coords == [43.247, 26.6958]

    incomplete_gen = PLEXOSGenerator(
        name="GEN_INCOMPLETE_BANDS",
        category="gas-cc",
        max_capacity=100.0,
        min_stable_level=10.0,
        heat_rate=[{"band": 1, "value": 43.247}, {"band": 2, "value": 26.6958}],
        load_point=[{"band": 1, "value": 40.0}],
    )
    incomplete_curve = (
        getters.get_thermal_operation_cost(incomplete_gen, context).unwrap().variable.value_curve
    )

    assert not isinstance(incomplete_curve, AverageRateCurve)


@pytest.mark.parametrize("min_output", [0.0, 10.0])
def test_operation_cost_load_point_at_minimum_output(tmp_path, min_output) -> None:
    context = make_context(tmp_path)
    gen = PLEXOSGenerator(
        name="GEN_BANDED",
        category="gas-cc",
        max_capacity=100.0,
        min_stable_level=min_output,
        heat_rate=[{"band": 1, "value": 12.0}, {"band": 2, "value": 8.0}],
        load_point=[{"band": 1, "value": min_output}, {"band": 2, "value": 100.0}],
    )
    curve = getters.get_thermal_operation_cost(gen, context).unwrap().variable.value_curve

    assert isinstance(curve, AverageRateCurve)
    points = curve.to_input_output().function_data.points
    assert [point.x for point in points] == [min_output, 100.0]
    assert [point.y for point in points] == [min_output * 12.0, 800.0]


def test_area_getter(tmp_path) -> None:
    """Test get_area getter."""
    context = make_context(tmp_path)
    context.source_system = System(name="source")
    context.target_system = System(name="target")

    # Create area in target
    area = Area(name="REGION1", category="area")
    context.target_system.add_component(area)

    # Create node
    _ = PLEXOSNode(name="NODE1", voltage=115.0)


def test_plexos_node_translates_to_acbus(node_context):
    test_cases = [
        ("p126", 126),
        ("p126_OSW", 100101),
        ("p1", 1),
        ("p100", 100),
        ("bus", 100102),
        ("anotherbus", 100103),
        ("bus", 100102),
        ("foo123bar", 123),
        ("no_digits_here", 100104),
        ("p126_OSW2", 2),
    ]
    for name, expected in test_cases:
        result = utils.extract_number_from_name(name, node_context)
        assert result == expected, f"Failed for {name}: got {result}, expected {expected}"
