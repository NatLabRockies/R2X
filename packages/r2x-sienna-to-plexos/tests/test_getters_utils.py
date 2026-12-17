"""Tests for getters_utils multiband conversion functions."""

import types
from datetime import datetime, timedelta

import pytest
from infrasys.cost_curves import CostCurve, FuelCurve, UnitSystem
from infrasys.function_data import LinearFunctionData, PiecewiseLinearData, QuadraticFunctionData, XYCoords
from infrasys.value_curves import InputOutputCurve, LinearCurve
from plexosdb import CollectionEnum
from r2x_plexos.models import (
    PLEXOSBattery,
    PLEXOSGenerator,
    PLEXOSInterface,
    PLEXOSLine,
    PLEXOSMembership,
    PLEXOSNode,
    PLEXOSPropertyValue,
    PLEXOSRegion,
    PLEXOSReserve,
    PLEXOSStorage,
    PLEXOSTransformer,
)
from r2x_sienna.models import (
    ACBus,
    Arc,
    Area,
    EnergyReservoirStorage,
    ThermalStandard,
    Transformer2W,
    VariableReserve,
)
from r2x_sienna.models.costs import ThermalGenerationCost
from r2x_sienna.models.enums import ACBusTypes, PrimeMoversType, ReserveType, StorageTechs, ThermalFuels
from r2x_sienna.models.named_tuples import Complex, InputOutput, MinMax, UpDown
from r2x_sienna_to_plexos import getters_utils

from r2x_core import PluginContext, System


@pytest.fixture
def context():
    ctx = PluginContext(config=None, store=None)
    ctx.source_system = System(name="source")
    ctx.target_system = System(name="target")
    return ctx


def test_extract_base_name_variants():
    assert getters_utils._extract_base_name("foo_Turbine") == "foo"
    assert getters_utils._extract_base_name("foo_Reservoir_head") == "foo"
    assert getters_utils._extract_base_name("foo_Reservoir_tail") == "foo"
    assert getters_utils._extract_base_name("foo_Reservoir") == "foo"
    assert getters_utils._extract_base_name("foo") == "foo"


def test_normalize_value_curve_all_types():
    from infrasys.function_data import LinearFunctionData

    curve = InputOutputCurve(function_data=LinearFunctionData(proportional_term=1, constant_term=2))
    assert getters_utils.normalize_value_curve(curve) is curve

    from infrasys.value_curves import AverageRateCurve, IncrementalCurve

    class DummyInc(IncrementalCurve):
        def to_input_output(self):
            return "ok"

    class DummyAvg(AverageRateCurve):
        def to_input_output(self):
            return "ok"

    fd = LinearFunctionData(proportional_term=1, constant_term=2)
    assert getters_utils.normalize_value_curve(DummyInc(function_data=fd, initial_input=0.0)) == "ok"
    assert getters_utils.normalize_value_curve(DummyAvg(function_data=fd, initial_input=0.0)) == "ok"

    class BadInc(IncrementalCurve):
        def to_input_output(self):
            raise Exception("fail")

    assert getters_utils.normalize_value_curve(BadInc(function_data=fd, initial_input=0.0)) is None
    assert getters_utils.normalize_value_curve(123) is None


def test_extract_piecewise_segments_empty_and_bad_dx():
    assert getters_utils.extract_piecewise_segments([]) == ([], [])
    pts = [XYCoords(0, 0), XYCoords(0, 1), XYCoords(2, 5)]
    load, slopes = getters_utils.extract_piecewise_segments(pts)
    assert load == [2.0]
    assert slopes == [2.0]


def test_resolve_base_power_variants():
    class C:
        pass

    c = C()
    c.base_power = 5
    assert getters_utils.resolve_base_power(c) == 5.0
    del c.base_power
    c.system_base = 7
    assert getters_utils.resolve_base_power(c) == 7.0
    del c.system_base
    assert getters_utils.resolve_base_power(c) == 1.0


def test_compute_heat_rate_data_none_curve():
    class Dummy:
        operation_cost = type(
            "OC",
            (),
            {
                "variable": FuelCurve(
                    value_curve=LinearCurve(10.0, 12),
                    vom_cost=LinearCurve(10.0),
                    fuel_cost=0.05,
                    power_units=UnitSystem.NATURAL_UNITS,
                )
            },
        )()

    d = Dummy()
    assert getters_utils.compute_heat_rate_data(d) == {
        "heat_rate": 10.0,
        "heat_rate_incr": 10.0,
        "heat_rate_base": 12.0,
    }


def test_compute_heat_rate_data_mapping_variable():
    class Dummy:
        def __init__(self):
            self.operation_cost = {
                "variable": {
                    "value_curve": LinearCurve(10.0, 12),
                    "fuel_cost": 0.05,
                }
            }

    d = Dummy()
    assert getters_utils.compute_heat_rate_data(d) == {
        "heat_rate": 10.0,
        "heat_rate_incr": 10.0,
        "heat_rate_base": 12.0,
    }


def test_compute_heat_rate_data_mapping_serialized_curve():
    class Dummy:
        def __init__(self):
            self.operation_cost = {
                "variable": {
                    "fuel_cost": 2.644,
                    "value_curve": {
                        "initial_input": 134.0,
                        "function_data": {
                            "constant_term": 0.134,
                            "proportional_term": 12.62,
                        },
                    },
                }
            }

    d = Dummy()
    assert getters_utils.compute_heat_rate_data(d) == {
        "heat_rate": 12.62,
        "heat_rate_incr": 12.62,
        "heat_rate_base": 0.134,
    }


def test_compute_heat_rate_data_mapping_x_coords_y_coords_curve():
    class Dummy:
        def __init__(self):
            self.operation_cost = {
                "variable": {
                    "fuel_cost": 2.644,
                    "value_curve": {
                        "input_at_zero": None,
                        "initial_input": 0.0,
                        "function_data": {
                            "x_coords": [0.0, 76.2],
                            "y_coords": [8.389],
                        },
                    },
                }
            }

    d = Dummy()
    result = getters_utils.compute_heat_rate_data(d)
    assert "heat_rate_incr" in result
    assert isinstance(result["heat_rate_incr"], PLEXOSPropertyValue)
    assert result["heat_rate_incr"].get_bands() == [1]


def test_compute_markup_data_piecewise():
    class Dummy:
        operation_cost = type(
            "OC",
            (),
            {
                "variable": CostCurve(
                    vom_cost=InputOutputCurve(
                        function_data=PiecewiseLinearData(points=[XYCoords(0, 0), XYCoords(10, 10)])
                    ),
                    value_curve=LinearCurve(0),
                    power_units=UnitSystem.NATURAL_UNITS,
                )
            },
        )()

    d = Dummy()
    result = getters_utils.compute_markup_data(d)
    assert "mark_up_point" in result
    assert "mark_up" in result


def test_coerce_value_variants():
    pv = PLEXOSPropertyValue()
    assert getters_utils.coerce_value(pv) is pv
    assert getters_utils.coerce_value(5) == 5.0
    assert getters_utils.coerce_value(None, default=7.5) == 7.5


def test_ensure_region_node_memberships(context):
    area1 = Area(name="A1")
    area2 = Area(name="A2")
    node1 = PLEXOSNode(name="N1")
    node2 = PLEXOSNode(name="N2")
    region1 = PLEXOSRegion(name="A1")
    region2 = PLEXOSRegion(name="A2")
    context.source_system.add_component(area1)
    context.source_system.add_component(area2)
    bus1 = ACBus(name="N1", area=area1, number=1)
    bus2 = ACBus(name="N2", area=area2, number=2)
    context.target_system.add_component(region1)
    context.target_system.add_component(region2)
    context.target_system.add_component(node1)
    context.target_system.add_component(node2)
    context.source_system.add_component(bus1)
    context.source_system.add_component(bus2)
    getters_utils.ensure_region_node_memberships(context)
    for node in [node1, node2]:
        memberships = context.target_system.get_supplemental_attributes_with_component(node, PLEXOSMembership)
        assert any(m.collection == CollectionEnum.Region for m in memberships)


def test_ensure_region_node_memberships_matches_source_bus_by_uuid_when_names_differ(context):
    area = Area(name="A1")
    region = PLEXOSRegion(name="A1")
    source_bus = ACBus(name="SourceNode", area=area, number=1)
    translated_node = PLEXOSNode(name="RenamedNode", uuid=source_bus.uuid)

    context.source_system.add_component(area)
    context.source_system.add_component(source_bus)
    context.target_system.add_component(region)
    context.target_system.add_component(translated_node)

    getters_utils.ensure_region_node_memberships(context)

    memberships = context.target_system.get_supplemental_attributes_with_component(
        translated_node, PLEXOSMembership
    )
    assert any(
        m.collection == CollectionEnum.Region
        and m.parent_object == translated_node
        and m.child_object == region
        for m in memberships
    )


def test_ensure_transformer_node_memberships(context):
    node1 = PLEXOSNode(name="N1")
    node2 = PLEXOSNode(name="N2")
    bus_from = ACBus(name="N1", number=1)
    bus_to = ACBus(name="N2", number=2)
    context.source_system.add_component(bus_from)
    context.source_system.add_component(bus_to)

    arc = Arc(from_to=bus_from, to_from=bus_to)
    context.source_system.add_component(arc)

    transformer = Transformer2W(
        name="T1",
        arc=arc,
        primary_shunt=Complex(real=0.0, imag=0.0),
        rating=50.0,
        base_power=2.0,
        x=0.1,
        r=0.01,
    )
    target_transformer = PLEXOSTransformer(name="T1")
    context.source_system.add_component(transformer)
    context.target_system.add_component(node1)
    context.target_system.add_component(node2)
    context.target_system.add_component(target_transformer)
    getters_utils.ensure_transformer_node_memberships(context)
    memberships = context.target_system.get_supplemental_attributes_with_component(
        target_transformer, PLEXOSMembership
    )
    assert any(m.collection in (CollectionEnum.NodeFrom, CollectionEnum.NodeTo) for m in memberships)


def test_ensure_reference_node_memberships_creates_one_per_region(context):
    area_ref = Area(name="A1")
    area_other = Area(name="A2")
    region_ref = PLEXOSRegion(name="A1")
    region_other = PLEXOSRegion(name="A2")
    node_ref = PLEXOSNode(name="N1", voltage=138.0, load_participation_factor=0.3)
    node_other = PLEXOSNode(name="N2", voltage=230.0, load_participation_factor=0.2)
    bus_ref = ACBus(name="N1", number=1, bustype=ACBusTypes.REF, area=area_ref)
    bus_other = ACBus(name="N2", number=2, bustype=ACBusTypes.PQ, area=area_other)

    context.source_system.add_component(area_ref)
    context.source_system.add_component(area_other)
    context.target_system.add_component(region_ref)
    context.target_system.add_component(region_other)
    context.target_system.add_component(node_ref)
    context.target_system.add_component(node_other)
    context.source_system.add_component(bus_ref)
    context.source_system.add_component(bus_other)

    getters_utils.ensure_reference_node_memberships(context)

    ref_memberships = context.target_system.get_supplemental_attributes_with_component(
        node_ref, PLEXOSMembership
    )
    other_memberships = context.target_system.get_supplemental_attributes_with_component(
        node_other, PLEXOSMembership
    )

    assert any(
        m.collection == CollectionEnum.ReferenceNode
        and m.parent_object == region_ref
        and m.child_object == node_ref
        for m in ref_memberships
    )
    assert any(
        m.collection == CollectionEnum.ReferenceNode
        and m.parent_object == region_other
        and m.child_object == node_other
        for m in other_memberships
    )


def test_ensure_reference_node_memberships_prefers_slack_bus_when_present(context):
    area = Area(name="A1")
    region = PLEXOSRegion(name="A1")
    node_slack = PLEXOSNode(name="N1", voltage=115.0, load_participation_factor=0.1)
    node_non_slack = PLEXOSNode(name="N2", voltage=500.0, load_participation_factor=0.9)
    bus_slack = ACBus(name="N1", number=1, bustype=ACBusTypes.REF, area=area)
    bus_non_slack = ACBus(name="N2", number=2, bustype=ACBusTypes.PQ, area=area)

    context.source_system.add_component(area)
    context.target_system.add_component(region)
    context.target_system.add_component(node_slack)
    context.target_system.add_component(node_non_slack)
    context.source_system.add_component(bus_slack)
    context.source_system.add_component(bus_non_slack)

    getters_utils.ensure_reference_node_memberships(context)

    slack_memberships = context.target_system.get_supplemental_attributes_with_component(
        node_slack, PLEXOSMembership
    )
    non_slack_memberships = context.target_system.get_supplemental_attributes_with_component(
        node_non_slack, PLEXOSMembership
    )

    assert any(
        m.collection == CollectionEnum.ReferenceNode
        and m.parent_object == region
        and m.child_object == node_slack
        for m in slack_memberships
    )
    assert not any(
        m.collection == CollectionEnum.ReferenceNode and m.parent_object == region
        for m in non_slack_memberships
    )


def test_ensure_reference_node_memberships_fallback_uses_voltage_then_lpf(context):
    area = Area(name="A1")
    region = PLEXOSRegion(name="A1")
    node_low = PLEXOSNode(name="N1", voltage=115.0, load_participation_factor=0.9)
    node_mid = PLEXOSNode(name="N2", voltage=230.0, load_participation_factor=0.1)
    node_best = PLEXOSNode(name="N3", voltage=230.0, load_participation_factor=0.6)
    bus_low = ACBus(name="N1", number=1, bustype=ACBusTypes.PQ, area=area)
    bus_mid = ACBus(name="N2", number=2, bustype=ACBusTypes.PQ, area=area)
    bus_best = ACBus(name="N3", number=3, bustype=ACBusTypes.PQ, area=area)

    context.source_system.add_component(area)
    context.target_system.add_component(region)
    context.target_system.add_component(node_low)
    context.target_system.add_component(node_mid)
    context.target_system.add_component(node_best)
    context.source_system.add_component(bus_low)
    context.source_system.add_component(bus_mid)
    context.source_system.add_component(bus_best)

    getters_utils.ensure_reference_node_memberships(context)

    best_memberships = context.target_system.get_supplemental_attributes_with_component(
        node_best, PLEXOSMembership
    )
    assert any(
        m.collection == CollectionEnum.ReferenceNode
        and m.parent_object == region
        and m.child_object == node_best
        for m in best_memberships
    )


def test_ensure_reference_node_memberships_uses_existing_region_memberships_when_names_differ(context):
    area = Area(name="A1")
    region = PLEXOSRegion(name="A1")
    bus = ACBus(name="Source-Bus-1", number=1, bustype=ACBusTypes.PQ, area=area)
    translated_node = PLEXOSNode(name="Translated-Node-1", voltage=230.0, load_participation_factor=0.2)

    context.source_system.add_component(area)
    context.source_system.add_component(bus)
    context.target_system.add_component(region)
    context.target_system.add_component(translated_node)

    # Pre-existing Region membership can be node->region for CollectionEnum.Region.
    region_membership = PLEXOSMembership(
        parent_object=translated_node,
        child_object=region,
        collection=CollectionEnum.Region,
    )
    context.target_system.add_supplemental_attribute(translated_node, region_membership)
    context.target_system.add_supplemental_attribute(region, region_membership)

    getters_utils.ensure_reference_node_memberships(context)

    node_memberships = context.target_system.get_supplemental_attributes_with_component(
        translated_node, PLEXOSMembership
    )
    assert any(
        m.collection == CollectionEnum.ReferenceNode
        and m.parent_object == region
        and m.child_object == translated_node
        for m in node_memberships
    )


def test_ensure_reference_node_memberships_prefers_translated_slack_flag_when_names_differ(context):
    area = Area(name="A1")
    region = PLEXOSRegion(name="A1")
    slack_bus = ACBus(name="Source-Slack", number=1, bustype=ACBusTypes.SLACK, area=area)
    normal_bus = ACBus(name="Source-Normal", number=2, bustype=ACBusTypes.PQ, area=area)

    slack_node = PLEXOSNode(name="RenamedSlack", voltage=115.0, load_participation_factor=0.2, is_slack_bus=1)
    normal_node = PLEXOSNode(
        name="RenamedNormal", voltage=500.0, load_participation_factor=0.9, is_slack_bus=0
    )

    context.source_system.add_component(area)
    context.source_system.add_component(slack_bus)
    context.source_system.add_component(normal_bus)
    context.target_system.add_component(region)
    context.target_system.add_component(slack_node)
    context.target_system.add_component(normal_node)

    slack_region_membership = PLEXOSMembership(
        parent_object=slack_node,
        child_object=region,
        collection=CollectionEnum.Region,
    )
    normal_region_membership = PLEXOSMembership(
        parent_object=normal_node,
        child_object=region,
        collection=CollectionEnum.Region,
    )
    context.target_system.add_supplemental_attribute(slack_node, slack_region_membership)
    context.target_system.add_supplemental_attribute(region, slack_region_membership)
    context.target_system.add_supplemental_attribute(normal_node, normal_region_membership)
    context.target_system.add_supplemental_attribute(region, normal_region_membership)

    getters_utils.ensure_reference_node_memberships(context)

    slack_memberships = context.target_system.get_supplemental_attributes_with_component(
        slack_node, PLEXOSMembership
    )
    normal_memberships = context.target_system.get_supplemental_attributes_with_component(
        normal_node, PLEXOSMembership
    )

    assert any(
        m.collection == CollectionEnum.ReferenceNode
        and m.parent_object == region
        and m.child_object == slack_node
        for m in slack_memberships
    )
    assert not any(
        m.collection == CollectionEnum.ReferenceNode
        and m.parent_object == region
        and m.child_object == normal_node
        for m in normal_memberships
    )


def test_ensure_reference_node_memberships_creates_one_per_region_with_global_fallback(context):
    region1 = PLEXOSRegion(name="A1")
    region2 = PLEXOSRegion(name="A2")
    node = PLEXOSNode(name="OnlyNode", voltage=138.0, load_participation_factor=0.4)

    context.target_system.add_component(region1)
    context.target_system.add_component(region2)
    context.target_system.add_component(node)

    getters_utils.ensure_reference_node_memberships(context)

    memberships = context.target_system.get_supplemental_attributes_with_component(node, PLEXOSMembership)
    ref_memberships = [m for m in memberships if m.collection == CollectionEnum.ReferenceNode]

    assert any(m.parent_object == region1 and m.child_object == node for m in ref_memberships)
    assert any(m.parent_object == region2 and m.child_object == node for m in ref_memberships)


def test_ensure_head_tail_storage_generator_membership(context, monkeypatch):
    import r2x_sienna_to_plexos.getters as getters_mod

    monkey_source = types.SimpleNamespace(name="foo_head")
    monkey_source_tail = types.SimpleNamespace(name="foo_tail")

    def monkeypatch_get_components(comp_type):
        return (
            [monkey_source, monkey_source_tail]
            if getattr(comp_type, "__name__", "") == "HydroPumpedStorage"
            else []
        )

    context.source_system.get_components = monkeypatch_get_components
    monkeypatch.setattr(
        getters_mod,
        "_build_generator_display_name_index",
        lambda _ctx: {
            "foo_head": "foo_head",
            "foo_tail": "foo_tail",
        },
    )

    gen = PLEXOSGenerator(name="foo_head")
    storage = PLEXOSStorage(name="foo_head")
    context.target_system.add_component(gen)
    context.target_system.add_component(storage)
    getters_utils.ensure_head_storage_generator_membership(context)
    memberships = context.target_system.get_supplemental_attributes_with_component(gen, PLEXOSMembership)
    assert any(m.collection == CollectionEnum.HeadStorage for m in memberships)
    gen2 = PLEXOSGenerator(name="foo_tail")
    storage2 = PLEXOSStorage(name="foo_tail")
    context.target_system.add_component(gen2)
    context.target_system.add_component(storage2)
    getters_utils.ensure_tail_storage_generator_membership(context)
    memberships2 = context.target_system.get_supplemental_attributes_with_component(gen2, PLEXOSMembership)
    assert any(m.collection == CollectionEnum.TailStorage for m in memberships2)


def test_ensure_pumped_hydro_storage_memberships(context):
    gen_head = PLEXOSGenerator(name="foo_head")
    gen_tail = PLEXOSGenerator(name="foo_tail")
    storage_head = PLEXOSStorage(name="foo_head")
    storage_tail = PLEXOSStorage(name="foo_tail")
    context.target_system.add_component(gen_head)
    context.target_system.add_component(gen_tail)
    context.target_system.add_component(storage_head)
    context.target_system.add_component(storage_tail)
    getters_utils.ensure_pumped_hydro_storage_memberships(context)
    memberships_head = context.target_system.get_supplemental_attributes_with_component(
        gen_head, PLEXOSMembership
    )
    memberships_tail = context.target_system.get_supplemental_attributes_with_component(
        gen_tail, PLEXOSMembership
    )
    assert any(m.collection == CollectionEnum.HeadStorage for m in memberships_head)
    assert any(m.collection == CollectionEnum.TailStorage for m in memberships_tail)


def test_ensure_pumped_hydro_storages_created_synthesizes_missing(context):
    # Pumped-hydro generator with no head/tail storage attached.
    gen = PLEXOSGenerator(name="ph_gen", category="pumped-hydro", max_capacity=200.0)
    context.target_system.add_component(gen)

    # Hydro generator should be ignored entirely.
    hydro_gen = PLEXOSGenerator(name="hydro_gen", category="hydro", max_capacity=50.0)
    context.target_system.add_component(hydro_gen)

    getters_utils.ensure_pumped_hydro_storages_created(context)

    storages = {s.name: s for s in context.target_system.get_components(PLEXOSStorage)}
    assert "ph_gen_head" in storages
    assert "ph_gen_tail" in storages
    assert storages["ph_gen_head"].units == 1
    # 200 MW * 10 h / 1000 = 2.0 GWh; initial volume is half-full.
    assert storages["ph_gen_head"].max_volume == 2.0
    assert storages["ph_gen_head"].initial_volume == 1.0

    memberships = context.target_system.get_supplemental_attributes_with_component(gen, PLEXOSMembership)
    assert any(m.collection == CollectionEnum.HeadStorage for m in memberships)
    assert any(m.collection == CollectionEnum.TailStorage for m in memberships)

    # Hydro generator gets nothing synthesized.
    assert "hydro_gen_head" not in storages
    assert "hydro_gen_tail" not in storages


def test_ensure_pumped_hydro_storages_created_skips_when_already_attached(context):
    gen = PLEXOSGenerator(name="ph_gen", category="pumped-hydro", max_capacity=100.0)
    head_storage = PLEXOSStorage(name="existing_head")
    tail_storage = PLEXOSStorage(name="existing_tail")
    context.target_system.add_component(gen)
    context.target_system.add_component(head_storage)
    context.target_system.add_component(tail_storage)
    getters_utils._ensure_membership(context, gen, head_storage, CollectionEnum.HeadStorage)
    getters_utils._ensure_membership(context, gen, tail_storage, CollectionEnum.TailStorage)

    getters_utils.ensure_pumped_hydro_storages_created(context)

    storages = {s.name for s in context.target_system.get_components(PLEXOSStorage)}
    assert storages == {"existing_head", "existing_tail"}


def test_ensure_generator_node_memberships(context):
    area = Area(name="A1")
    bus = ACBus(name="N1", area=area, number=1)
    gen = ThermalStandard(
        name="GEN1",
        bus=bus,
        active_power=0.0,
        reactive_power=0.0,
        rating=1,
        base_power=220.0,
        must_run=False,
        status=True,
        time_at_status=0.0,
        active_power_limits=MinMax(min=22.0, max=220.0),
        ramp_limits=UpDown(up=88.0, down=66.0),
        time_limits=UpDown(up=3.0, down=1.5),
        prime_mover_type=PrimeMoversType.CC,
        fuel=ThermalFuels.NATURAL_GAS,
        operation_cost=ThermalGenerationCost(
            variable=FuelCurve(
                value_curve=InputOutputCurve(
                    function_data=QuadraticFunctionData(
                        quadratic_term=0.015,
                        proportional_term=9.8,
                        constant_term=120.0,
                    )
                ),
                fuel_cost=2.1,
                power_units=UnitSystem.NATURAL_UNITS,
            ),
        ),
    )
    node = PLEXOSNode(name="N1")
    plexos_gen = PLEXOSGenerator(name="GEN1")
    context.source_system.add_component(area)
    context.source_system.add_component(bus)
    context.source_system.add_component(gen)
    context.target_system.add_component(plexos_gen)
    context.target_system.add_component(node)
    getters_utils.ensure_generator_node_memberships(context)
    memberships = context.target_system.get_supplemental_attributes_with_component(
        plexos_gen, PLEXOSMembership
    )
    assert any(m.collection.name == "Nodes" for m in memberships)


def test_ensure_battery_node_memberships(context):
    area = Area(name="A1")
    bus = ACBus(name="N2", area=area, number=1)
    battery = EnergyReservoirStorage(
        name="BAT1",
        available=True,
        bus=bus,
        prime_mover_type=PrimeMoversType.BA,
        storage_technology_type=StorageTechs.OTHER_CHEM,
        storage_capacity=1000.0,
        storage_level_limits=MinMax(min=0.1, max=0.9),
        initial_storage_capacity_level=0.5,
        rating=250.0,
        active_power=0.0,
        input_active_power_limits=MinMax(min=0.0, max=200.0),
        output_active_power_limits=MinMax(min=0.0, max=200.0),
        efficiency=InputOutput(input=0.95, output=0.95),
        reactive_power=0.0,
        reactive_power_limits=MinMax(min=-50.0, max=50.0),
        base_power=250.0,
        conversion_factor=1.0,
        storage_target=0.5,
        cycle_limits=5000,
    )
    node = PLEXOSNode(name="N2")
    plexos_battery = PLEXOSBattery(name="BAT1")
    context.source_system.add_component(area)
    context.source_system.add_component(bus)
    context.source_system.add_component(battery)
    context.target_system.add_component(plexos_battery)
    context.target_system.add_component(node)
    getters_utils.ensure_battery_node_memberships(context)
    memberships = context.target_system.get_supplemental_attributes_with_component(
        plexos_battery, PLEXOSMembership
    )
    assert any(m.collection.name == "Nodes" for m in memberships)


def test_ensure_head_storage_generator_membership(context, monkeypatch):
    import r2x_sienna_to_plexos.getters as getters_mod

    context.source_system.get_components = lambda comp_type: (
        [types.SimpleNamespace(name="GEN_head")]
        if getattr(comp_type, "__name__", "") == "HydroPumpedStorage"
        else []
    )
    monkeypatch.setattr(
        getters_mod,
        "_build_generator_display_name_index",
        lambda _ctx: {"GEN_head": "GEN_head"},
    )

    gen = PLEXOSGenerator(name="GEN_head")
    storage = PLEXOSStorage(name="GEN_head")
    context.target_system.add_component(gen)
    context.target_system.add_component(storage)
    getters_utils.ensure_head_storage_generator_membership(context)
    memberships = context.target_system.get_supplemental_attributes_with_component(gen, PLEXOSMembership)
    assert any(m.collection.name == "HeadStorage" for m in memberships)


def test_ensure_tail_storage_generator_membership(context, monkeypatch):
    import r2x_sienna_to_plexos.getters as getters_mod

    context.source_system.get_components = lambda comp_type: (
        [types.SimpleNamespace(name="GEN_tail")]
        if getattr(comp_type, "__name__", "") == "HydroPumpedStorage"
        else []
    )
    monkeypatch.setattr(
        getters_mod,
        "_build_generator_display_name_index",
        lambda _ctx: {"GEN_tail": "GEN_tail"},
    )

    gen = PLEXOSGenerator(name="GEN_tail")
    storage = PLEXOSStorage(name="GEN_tail")
    context.target_system.add_component(gen)
    context.target_system.add_component(storage)
    getters_utils.ensure_tail_storage_generator_membership(context)
    memberships = context.target_system.get_supplemental_attributes_with_component(gen, PLEXOSMembership)
    assert any(m.collection.name == "TailStorage" for m in memberships)


def test_compute_heat_rate_data_linear():
    fd = LinearFunctionData(proportional_term=11.0, constant_term=2.0)
    ioc = InputOutputCurve(function_data=fd)
    fc = FuelCurve(
        value_curve=ioc,
        power_units=UnitSystem.NATURAL_UNITS,
        fuel_cost=0.0,
    )

    class DummyCost:
        variable = fc

    class DummyComponent:
        operation_cost = DummyCost()

    result = getters_utils.compute_heat_rate_data(DummyComponent())
    assert result["heat_rate"] == 11.0
    assert result["heat_rate_base"] == 2.0


def test_compute_heat_rate_data_quadratic():
    fd = QuadraticFunctionData(proportional_term=2.0, constant_term=1.0, quadratic_term=3.0)
    ioc = InputOutputCurve(function_data=fd)
    fc = FuelCurve(
        value_curve=ioc,
        power_units=UnitSystem.NATURAL_UNITS,
        fuel_cost=0.0,
    )

    class DummyCost:
        variable = fc

    class DummyComponent:
        operation_cost = DummyCost()

    result = getters_utils.compute_heat_rate_data(DummyComponent())
    assert result["heat_rate_base"] == 1.0
    assert result["heat_rate"] == 2.0
    assert result["heat_rate_incr"] == 2.0


def test_compute_heat_rate_data_piecewise():
    points = [XYCoords(0, 0), XYCoords(10, 20), XYCoords(20, 40)]
    fd = PiecewiseLinearData(points=points)
    ioc = InputOutputCurve(function_data=fd)
    fc = FuelCurve(
        value_curve=ioc,
        power_units=UnitSystem.NATURAL_UNITS,
        fuel_cost=0.0,
    )

    class DummyCost:
        variable = fc

    class DummyComponent:
        operation_cost = DummyCost()

    result = getters_utils.compute_heat_rate_data(DummyComponent())
    assert "load_point" in result
    assert "heat_rate_incr" in result


def test_compute_heat_rate_data_invalid():
    class DummyComponent:
        pass

    assert getters_utils.compute_heat_rate_data(DummyComponent()) == {}

    class DummyCost:
        variable = object()

    class DummyComponent2:
        operation_cost = DummyCost()

    assert getters_utils.compute_heat_rate_data(DummyComponent2()) == {}

    class DummyFuelCurve:
        value_curve = None

    class DummyCost2:
        variable = DummyFuelCurve()

    class DummyComponent3:
        operation_cost = DummyCost2()

    assert getters_utils.compute_heat_rate_data(DummyComponent3()) == {}


def test_compute_heat_rate_data_curve_with_none_function_data():
    class DummyCurve:
        function_data = None

    class DummyFuelCurve:
        value_curve = DummyCurve()

    class DummyCost:
        variable = DummyFuelCurve()

    class DummyComponent:
        operation_cost = DummyCost()

    assert getters_utils.compute_heat_rate_data(DummyComponent()) == {}


def test_extract_piecewise_segments_empty():
    assert getters_utils.extract_piecewise_segments([]) == ([], [])


def test_extract_piecewise_segments_negative_dx():
    points = [XYCoords(0, 0), XYCoords(0, 10), XYCoords(10, 20)]
    load_points, slopes = getters_utils.extract_piecewise_segments(points)
    assert load_points == [10.0]
    assert slopes == [1.0]


def test_extract_piecewise_segments_normal():
    points = [XYCoords(0, 0), XYCoords(10, 20), XYCoords(20, 40)]
    load_points, slopes = getters_utils.extract_piecewise_segments(points)
    assert load_points == [10.0, 20.0]
    assert slopes == [2.0, 2.0]


def test_resolve_base_power_with_base_power():
    class Dummy:
        base_power = 5.0

    assert getters_utils.resolve_base_power(Dummy()) == 5.0


def test_resolve_base_power_with_system_base():
    from r2x_core import System

    system = System(name="s", system_base=100.0)
    bus = ACBus(name="B", number=1, base_voltage=115.0)
    system.add_component(bus)

    assert getters_utils.resolve_base_power(bus) == 100.0


def test_resolve_base_power_default():
    class Dummy:
        pass

    assert getters_utils.resolve_base_power(Dummy()) == 1.0


def test_coerce_value_none():
    assert getters_utils.coerce_value(None) == 0.0


def test_coerce_value_float():
    assert getters_utils.coerce_value(3.5) == 3.5


def test_coerce_value_plexos_property_value():
    val = PLEXOSPropertyValue()
    assert getters_utils.coerce_value(val) is val


def test_create_multiband_heat_rate_and_markup():
    load_points = [10, 20]
    slopes = [2, 3]
    lp, hp = getters_utils.create_multiband_heat_rate(load_points, slopes)
    mp, mkp = getters_utils.create_multiband_markup(load_points, slopes)
    assert lp.get_bands() == [1, 2]
    assert hp.get_bands() == [1, 2]
    assert mp.get_bands() == [1, 2]
    assert mkp.get_bands() == [1, 2]


def test_normalize_value_curve_input_output():
    fd = LinearFunctionData(proportional_term=1.0, constant_term=2.0)
    ioc = InputOutputCurve(function_data=fd)
    assert getters_utils.normalize_value_curve(ioc) is ioc


def test_normalize_value_curve_incremental_average():
    from infrasys.value_curves import AverageRateCurve, IncrementalCurve

    fd = LinearFunctionData(proportional_term=1.0, constant_term=2.0)

    class DummyIncremental(IncrementalCurve):
        def to_input_output(self):
            return "converted"

    dummy_inc = DummyIncremental(function_data=fd, initial_input=0.0)
    assert getters_utils.normalize_value_curve(dummy_inc) == "converted"

    class DummyAverage(AverageRateCurve):
        def to_input_output(self):
            return "converted"

    dummy_avg = DummyAverage(function_data=fd, initial_input=0.0)
    assert getters_utils.normalize_value_curve(dummy_avg) == "converted"


def test_normalize_value_curve_invalid():
    assert getters_utils.normalize_value_curve(object()) is None


def test_extract_base_name():
    assert getters_utils._extract_base_name("foo_Turbine") == "foo"
    assert getters_utils._extract_base_name("foo_Reservoir_head") == "foo"
    assert getters_utils._extract_base_name("foo_Reservoir_tail") == "foo"
    assert getters_utils._extract_base_name("foo_Reservoir") == "foo"
    assert getters_utils._extract_base_name("foo") == "foo"


def test_create_multiband_heat_rate_two_bands(two_band_load_points, two_band_heat_rate_slopes):
    """create_multiband_heat_rate returns two PLEXOSPropertyValue objects with 2 bands."""
    load_prop, heat_prop = getters_utils.create_multiband_heat_rate(
        two_band_load_points, two_band_heat_rate_slopes
    )
    assert load_prop.get_bands() == [1, 2]
    assert heat_prop.get_bands() == [1, 2]


def test_create_multiband_heat_rate_load_points_correct(two_band_load_points, two_band_heat_rate_slopes):
    load_prop, _ = getters_utils.create_multiband_heat_rate(two_band_load_points, two_band_heat_rate_slopes)
    assert len(load_prop._by_band.get(1, set())) == 1
    assert len(load_prop._by_band.get(2, set())) == 1


def test_create_multiband_heat_rate_slopes_correct(two_band_load_points, two_band_heat_rate_slopes):
    _, heat_prop = getters_utils.create_multiband_heat_rate(two_band_load_points, two_band_heat_rate_slopes)
    assert heat_prop.get_bands() == [1, 2]
    assert len(heat_prop._by_band) == 2


def test_create_multiband_heat_rate_three_bands(three_band_load_points, three_band_heat_rate_slopes):
    load_prop, heat_prop = getters_utils.create_multiband_heat_rate(
        three_band_load_points, three_band_heat_rate_slopes
    )
    assert load_prop.get_bands() == [1, 2, 3]
    assert heat_prop.get_bands() == [1, 2, 3]


def test_create_multiband_heat_rate_single_band(single_band_load_points, single_band_heat_rate_slope):
    load_prop, heat_prop = getters_utils.create_multiband_heat_rate(
        single_band_load_points, single_band_heat_rate_slope
    )
    assert load_prop.get_bands() == [1]
    assert heat_prop.get_bands() == [1]


def test_create_multiband_heat_rate_empty_input(empty_load_points, empty_slopes):
    load_prop, heat_prop = getters_utils.create_multiband_heat_rate(empty_load_points, empty_slopes)
    assert load_prop.get_bands() == []
    assert heat_prop.get_bands() == []


def test_create_multiband_heat_rate_returns_plexos_property_values(
    two_band_load_points, two_band_heat_rate_slopes
):
    load_prop, heat_prop = getters_utils.create_multiband_heat_rate(
        two_band_load_points, two_band_heat_rate_slopes
    )
    assert isinstance(load_prop, PLEXOSPropertyValue)
    assert isinstance(heat_prop, PLEXOSPropertyValue)


def test_create_multiband_markup_two_bands(two_band_load_points, two_band_markup_slopes):
    point_prop, markup_prop = getters_utils.create_multiband_markup(
        two_band_load_points, two_band_markup_slopes
    )
    assert point_prop.get_bands() == [1, 2]
    assert markup_prop.get_bands() == [1, 2]


def test_create_multiband_markup_load_points_correct(two_band_load_points, two_band_markup_slopes):
    point_prop, _ = getters_utils.create_multiband_markup(two_band_load_points, two_band_markup_slopes)
    assert len(point_prop._by_band.get(1, set())) == 1
    assert len(point_prop._by_band.get(2, set())) == 1


def test_create_multiband_markup_values_correct(two_band_load_points, two_band_markup_slopes):
    _, markup_prop = getters_utils.create_multiband_markup(two_band_load_points, two_band_markup_slopes)
    assert markup_prop.get_bands() == [1, 2]
    assert len(markup_prop._by_band) == 2


def test_create_multiband_markup_three_bands(three_band_load_points, three_band_markup_slopes):
    point_prop, markup_prop = getters_utils.create_multiband_markup(
        three_band_load_points, three_band_markup_slopes
    )
    assert point_prop.get_bands() == [1, 2, 3]
    assert markup_prop.get_bands() == [1, 2, 3]


def test_create_multiband_markup_single_band(single_band_load_points, two_band_markup_slopes):
    point_prop, markup_prop = getters_utils.create_multiband_markup(
        single_band_load_points, [two_band_markup_slopes[0]]
    )
    assert point_prop.get_bands() == [1]
    assert markup_prop.get_bands() == [1]


def test_create_multiband_markup_empty_input(empty_load_points, empty_slopes):
    point_prop, markup_prop = getters_utils.create_multiband_markup(empty_load_points, empty_slopes)
    assert point_prop.get_bands() == []
    assert markup_prop.get_bands() == []


def test_create_multiband_markup_returns_plexos_property_values(two_band_load_points, two_band_markup_slopes):
    point_prop, markup_prop = getters_utils.create_multiband_markup(
        two_band_load_points, two_band_markup_slopes
    )
    assert isinstance(point_prop, PLEXOSPropertyValue)
    assert isinstance(markup_prop, PLEXOSPropertyValue)


def test_create_multiband_heat_rate_band_numbering_starts_at_one(
    two_band_load_points, two_band_heat_rate_slopes
):
    load_prop, _ = getters_utils.create_multiband_heat_rate(two_band_load_points, two_band_heat_rate_slopes)
    bands = load_prop.get_bands()
    assert 0 not in bands
    assert 1 in bands
    assert 2 in bands


def test_create_multiband_markup_band_numbering_starts_at_one(two_band_load_points, two_band_markup_slopes):
    point_prop, _ = getters_utils.create_multiband_markup(two_band_load_points, two_band_markup_slopes)
    bands = point_prop.get_bands()
    assert 0 not in bands
    assert 1 in bands
    assert 2 in bands


def test_multiband_heat_rate_float_conversion(two_band_load_points, two_band_heat_rate_slopes):
    load_prop, heat_prop = getters_utils.create_multiband_heat_rate([60, 120], [12, 13])
    assert load_prop.get_bands() == [1, 2]
    assert heat_prop.get_bands() == [1, 2]


def test_multiband_markup_float_conversion(two_band_load_points, two_band_markup_slopes):
    point_prop, markup_prop = getters_utils.create_multiband_markup([40, 80], [13, 16])
    assert point_prop.get_bands() == [1, 2]
    assert markup_prop.get_bands() == [1, 2]


def test_bus_name_to_area_and_zone_cache_and_non_area_object(context):
    getters_utils._get_context_cache(context)["bus_name_to_area_and_zone"] = {"cached_bus": ("A", "Z")}
    assert getters_utils._bus_name_to_area_and_zone(context) == {"cached_bus": ("A", "Z")}

    getters_utils._get_context_cache(context).clear()
    context.source_system.get_components = lambda _comp_type: [
        types.SimpleNamespace(name="B1", area="A1", load_zone="Z1")
    ]
    mapping = getters_utils._bus_name_to_area_and_zone(context)
    assert mapping["B1"] == ("A1", "Z1")


def test_bus_name_to_area_and_zone_uses_zone_name_attribute(context):
    zone_like = types.SimpleNamespace(name="Z2")
    context.source_system.get_components = lambda _comp_type: [
        types.SimpleNamespace(name="B2", area="A2", load_zone=zone_like)
    ]
    mapping = getters_utils._bus_name_to_area_and_zone(context)
    assert mapping["B2"] == ("A2", "Z2")


def test_attach_reservoir_time_series_to_storage_paths(context):
    target_storage = PLEXOSStorage(name="Plant_head")

    reservoir = types.SimpleNamespace(
        name="Plant_Reservoir",
        ext={"NARIS_Pmax": 2.0},
        level_data_type="ENERGY",
    )

    context.source_system.get_components = lambda comp_type: (
        [reservoir] if comp_type.__name__ == "HydroReservoir" else []
    )
    context.source_system.time_series.has_time_series = lambda _component: True
    context.source_system.list_time_series = lambda _component: [
        types.SimpleNamespace(
            name="inflow",
            data=[1.0, 2.0],
            initial_timestamp=datetime(2020, 1, 1),
            resolution=timedelta(hours=1),
            features={},
        ),
        types.SimpleNamespace(
            name="max_active_power",
            data=[0.5, 1.0],
            initial_timestamp=datetime(2020, 1, 1),
            resolution=timedelta(hours=1),
            features={},
        ),
    ]
    context.target_system.has_time_series = lambda *_args, **_kwargs: False
    attached = []
    context.target_system.add_time_series = lambda ts, *_args, **_kwargs: attached.append(ts)
    getters_utils._attach_reservoir_time_series_to_storage(context, "Plant_head", target_storage)

    assert [ts.name for ts in attached] == ["natural_inflow", "max_active_power"]
    assert list(attached[1].data) == [1.0, 2.0]

    reservoir.name = "AlphaPlant_Reservoir"
    reservoir.ext = {}
    attached.clear()
    getters_utils._attach_reservoir_time_series_to_storage(context, "Alpha_head", target_storage)
    max_ts = next(ts for ts in attached if ts.name == "max_active_power")
    assert list(max_ts.data) == [0.5, 1.0]


def test_volume_reservoir_inflow_time_series_is_not_exported_as_mw(context):
    target_storage = PLEXOSStorage(name="Plant_head")
    reservoir = types.SimpleNamespace(
        name="Plant_Reservoir",
        ext={},
        level_data_type="USABLE_VOLUME",
    )
    source_ts = types.SimpleNamespace(
        name="inflow",
        data=[1.0, 2.0],
        initial_timestamp=datetime(2020, 1, 1),
        resolution=timedelta(hours=1),
        features={},
    )
    context.source_system.get_components = lambda comp_type: (
        [reservoir] if comp_type.__name__ == "HydroReservoir" else []
    )
    context.source_system.time_series.has_time_series = lambda _component: True
    context.source_system.list_time_series = lambda _component: [source_ts]
    context.target_system.has_time_series = lambda *_args, **_kwargs: False
    attached = []
    context.target_system.add_time_series = lambda ts, *_args, **_kwargs: attached.append(ts)

    getters_utils._attach_reservoir_time_series_to_storage(context, target_storage.name, target_storage)

    assert attached == []


def test_hydropumpturbine_driven_head_tail_memberships(context, monkeypatch):
    import r2x_sienna_to_plexos.getters as getters_mod

    monkeypatch.setattr(getters_mod, "_build_generator_display_name_index", lambda _ctx: {"TURB": "GEN"})
    monkeypatch.setattr(
        getters_utils, "_attach_reservoir_time_series_to_storage", lambda *_args, **_kwargs: None
    )

    gen = PLEXOSGenerator(name="GEN")
    context.target_system.add_component(gen)
    context.target_system.add_component(PLEXOSStorage(name="Plant_head"))
    context.target_system.add_component(PLEXOSStorage(name="Plant_tail"))

    head_res = types.SimpleNamespace(name="Plant_head", ext={})
    tail_res = types.SimpleNamespace(name="Plant_tail", ext={})
    turbine = types.SimpleNamespace(name="TURB", reservoirs=[head_res, tail_res])
    context.source_system.get_components = lambda comp_type: (
        [turbine] if comp_type.__name__ == "HydroPumpTurbine" else []
    )

    getters_utils.ensure_head_storage_generator_membership(context)
    getters_utils.ensure_tail_storage_generator_membership(context)

    memberships = context.target_system.get_supplemental_attributes_with_component(gen, PLEXOSMembership)
    assert any(m.collection == CollectionEnum.HeadStorage for m in memberships)
    assert any(m.collection == CollectionEnum.TailStorage for m in memberships)


def test_generator_reserve_interface_and_battery_memberships(context, monkeypatch):
    import r2x_sienna_to_plexos.getters as getters_mod
    import r2x_sienna_to_plexos.getters_mappings as mappings_mod

    monkeypatch.setattr(getters_mod, "_build_generator_display_name_index", lambda _ctx: {"SRC_GEN": "GEN_A"})
    attached = []
    monkeypatch.setattr(
        getters_mod,
        "_attach_generator_time_series",
        lambda _ctx, source_name, target_gen: attached.append((source_name, target_gen.name)),
    )
    monkeypatch.setattr(mappings_mod, "SOURCE_GENERATOR_TYPES", [dict])

    reserve_service = types.SimpleNamespace(name="RES_A")
    source_gen = types.SimpleNamespace(name="SRC_GEN", services=[reserve_service], bus=None)
    source_gen_missing_target = types.SimpleNamespace(
        name="SRC_MISSING", services=[reserve_service], bus=None
    )
    reserve_obj = VariableReserve(
        name="RES_A",
        reserve_type=ReserveType.SPINNING,
        vors=10.0,
        max_participation_factor=0.5,
        direction="UP",
        requirement=100.0,
    )
    source_battery = types.SimpleNamespace(name="BAT_A", services=[reserve_obj, object()], bus=None)
    source_interface = types.SimpleNamespace(name="IF_A", direction_mapping={"LINE_A": 1, "LINE_B": -1})

    def fake_get_components(comp_type, *_args, **_kwargs):
        name = getattr(comp_type, "__name__", "")
        if comp_type is dict:
            return [source_gen, source_gen_missing_target]
        if name == "EnergyReservoirStorage":
            return [source_battery]
        if name == "TransmissionInterface":
            return [source_interface]
        return []

    context.source_system.get_components = fake_get_components

    gen_a = PLEXOSGenerator(name="GEN_A")
    reserve = PLEXOSReserve(name="RES_A")
    battery = PLEXOSBattery(name="BAT_A")
    interface = PLEXOSInterface(name="IF_A")
    line = PLEXOSLine(name="LINE_A")
    context.target_system.add_component(gen_a)
    context.target_system.add_component(reserve)
    context.target_system.add_component(battery)
    context.target_system.add_component(interface)
    context.target_system.add_component(line)

    getters_utils.ensure_generator_time_series(context)
    getters_utils.ensure_reserve_generator_memberships(context)
    getters_utils.ensure_reserve_battery_memberships(context)
    getters_utils.ensure_interface_line_memberships(context)
    getters_utils.ensure_battery_node_memberships(context)

    assert attached == [("SRC_GEN", "GEN_A")]
    reserve_memberships = context.target_system.get_supplemental_attributes_with_component(
        reserve, PLEXOSMembership
    )
    assert any(m.collection == CollectionEnum.Generators for m in reserve_memberships)
    assert any(m.collection == CollectionEnum.Batteries for m in reserve_memberships)
    interface_memberships = context.target_system.get_supplemental_attributes_with_component(
        interface, PLEXOSMembership
    )
    assert any(m.collection == CollectionEnum.Lines for m in interface_memberships)


def test_ensure_reserve_time_series_scales_sequence_data(context, monkeypatch):
    source_reserve = VariableReserve(
        name="RES_SEQ",
        reserve_type=ReserveType.SPINNING,
        vors=10.0,
        max_participation_factor=0.5,
        direction="UP",
        requirement=100.0,
    )
    target_reserve = PLEXOSReserve(name="RES_SEQ")
    context.source_system.add_component(source_reserve)
    context.target_system.add_component(target_reserve)

    metadata = types.SimpleNamespace(name="requirement", features={"scenario": "base"})
    source_ts = types.SimpleNamespace(name="requirement", data=[1.0, 0.5], features={"scenario": "base"})

    context.source_system.base_power = "not-a-number"
    monkeypatch.setattr(getters_utils, "_reserve_profile_multiplier", lambda *_args: 1.0)
    monkeypatch.setattr(context.source_system.time_series, "has_time_series", lambda _component: True)
    monkeypatch.setattr(
        context.source_system.time_series,
        "list_time_series_metadata",
        lambda _component: [metadata],
    )
    monkeypatch.setattr(
        context.source_system,
        "list_time_series",
        lambda _component, name=None, **_kwargs: [source_ts],
    )

    added = []
    context.target_system.has_time_series = lambda *_args, **_kwargs: False
    context.target_system.add_time_series = lambda ts, reserve, **features: added.append(
        (ts, reserve, features)
    )

    getters_utils.ensure_reserve_time_series(context)

    assert len(added) == 1
    ts, reserve, features = added[0]
    assert reserve.name == "RES_SEQ"
    assert ts.name == "min_provision"
    assert ts.data == [100.0, 50.0]
    assert features == {"scenario": "base"}


def test_ensure_reserve_time_series_replaces_unscaled_target_series(context, monkeypatch):
    source_reserve = VariableReserve(
        name="RES_EXISTS",
        reserve_type=ReserveType.SPINNING,
        vors=10.0,
        max_participation_factor=0.5,
        direction="UP",
        requirement=100.0,
    )
    target_reserve = PLEXOSReserve(name="RES_EXISTS")
    context.source_system.add_component(source_reserve)
    context.target_system.add_component(target_reserve)

    metadata = types.SimpleNamespace(name="requirement", features={})
    source_ts = types.SimpleNamespace(name="requirement", data=[1.0], features={})

    monkeypatch.setattr(getters_utils, "_reserve_profile_multiplier", lambda *_args: 1.0)
    monkeypatch.setattr(context.source_system.time_series, "has_time_series", lambda _component: True)
    monkeypatch.setattr(
        context.source_system.time_series,
        "list_time_series_metadata",
        lambda _component: [metadata],
    )
    monkeypatch.setattr(
        context.source_system,
        "list_time_series",
        lambda _component, name=None, **_kwargs: [source_ts],
    )

    added = []
    removed = []
    context.source_system.base_power = 100.0
    existing_ts = types.SimpleNamespace(name="min_provision", data=[1.0])
    context.target_system.has_time_series = lambda _component, name=None, **_kwargs: (
        name
        in {
            "requirement",
            "min_provision",
        }
    )
    context.target_system.list_time_series = lambda *_args, **_kwargs: [existing_ts]
    context.target_system.remove_time_series = lambda _component, name=None, **_kwargs: removed.append(name)
    context.target_system.add_time_series = lambda *args, **kwargs: added.append((args, kwargs))

    getters_utils.ensure_reserve_time_series(context)

    assert removed == ["requirement", "min_provision"]
    assert len(added) == 1
    args, kwargs = added[0]
    assert args[0].name == "min_provision"
    assert args[0].data == [100.0]
    assert kwargs == {}


def test_ensure_reserve_time_series_collapses_requirement_variants_to_min_provision(context, monkeypatch):
    source_reserve = VariableReserve(
        name="RES_VARIANTS",
        reserve_type=ReserveType.SPINNING,
        vors=10.0,
        max_participation_factor=0.5,
        direction="UP",
        requirement=100.0,
    )
    target_reserve = PLEXOSReserve(name="RES_VARIANTS")
    context.source_system.add_component(source_reserve)
    context.target_system.add_component(target_reserve)

    metadata_entries = [
        types.SimpleNamespace(name="Requirement", features={"scenario": "base"}),
        types.SimpleNamespace(name="min-provision", features={"scenario": "base"}),
    ]
    monkeypatch.setattr(getters_utils, "_reserve_profile_multiplier", lambda *_args: 1.0)

    def _list_time_series(_component, name=None, **_kwargs):
        if name == "Requirement":
            return [types.SimpleNamespace(name="Requirement", data=[1.0], features={"scenario": "base"})]
        if name == "min-provision":
            return [types.SimpleNamespace(name="min-provision", data=[1.0], features={"scenario": "base"})]
        return []

    monkeypatch.setattr(context.source_system.time_series, "has_time_series", lambda _component: True)
    monkeypatch.setattr(
        context.source_system.time_series,
        "list_time_series_metadata",
        lambda _component: metadata_entries,
    )
    monkeypatch.setattr(context.source_system, "list_time_series", _list_time_series)

    added = []
    context.target_system.has_time_series = lambda *_args, **_kwargs: False
    context.target_system.add_time_series = lambda ts, reserve, **features: added.append(
        (ts, reserve, features)
    )

    getters_utils.ensure_reserve_time_series(context)

    assert len(added) == 1
    ts, reserve, features = added[0]
    assert reserve.name == "RES_VARIANTS"
    assert ts.name == "min_provision"
    assert ts.data == [100.0]
    assert features == {"scenario": "base"}


def test_ensure_reserve_time_series_replaces_matching_normalized_series(context):
    from infrasys import SingleTimeSeries
    from infrasys.normalization import NormalizationByValue
    from r2x_sienna.exporter import set_time_series_scaling_factor_multiplier

    source_reserve = VariableReserve(
        name="RES_NORMALIZED", reserve_type=ReserveType.SPINNING, direction="UP", requirement=0.01
    )
    target_reserve = PLEXOSReserve(name="RES_NORMALIZED")
    context.source_system.base_power = 100.0
    context.source_system.add_component(source_reserve)
    context.target_system.add_component(target_reserve)
    for system, reserve, name in (
        (context.source_system, source_reserve, "requirement"),
        (context.target_system, target_reserve, "min_provision"),
    ):
        system.add_time_series(
            SingleTimeSeries.from_array(
                data=[10.0, 20.0],
                name=name,
                initial_timestamp=datetime(2023, 1, 1),
                resolution=timedelta(hours=1),
                normalization=NormalizationByValue(value=20.0),
            ),
            reserve,
        )
    set_time_series_scaling_factor_multiplier(
        context.source_system, source_reserve, "requirement", "get_requirement"
    )

    getters_utils.ensure_reserve_time_series(context)

    result = context.target_system.get_time_series(target_reserve, name="min_provision")
    assert result.data_array == pytest.approx([0.5, 1.0])
    assert result.normalization is None


def test_attach_hydro_reservoir_inflow_to_generator_budget_adds_gwh_hydro_budget(context, monkeypatch):
    import r2x_sienna_to_plexos.getters as getters_mod

    monkeypatch.setattr(getters_utils, "HydroTurbine", object)
    monkeypatch.setattr(getters_utils, "HydroPumpTurbine", type("HydroPumpTurbine", (), {}))

    source_generator = types.SimpleNamespace(name="H1", rating=0.0, base_power=1.0)
    target_generator = PLEXOSGenerator(name="H1")
    reservoir = types.SimpleNamespace(name="R1", level_data_type="ENERGY")

    monkeypatch.setattr(getters_mod, "_build_reservoir_by_turbine_index", lambda _ctx: {"H1": reservoir})
    monkeypatch.setattr(context.source_system.time_series, "has_time_series", lambda _component: True)

    metadata = [
        types.SimpleNamespace(name="ignored", features={}),
        types.SimpleNamespace(name="inflow", features={"scenario": "base"}),
    ]
    monkeypatch.setattr(
        context.source_system.time_series,
        "list_time_series_metadata",
        lambda _component: metadata,
    )

    source_ts = types.SimpleNamespace(
        name="inflow",
        data=[1.0] * 400,
        initial_timestamp=datetime(2025, 1, 1),
        resolution=timedelta(hours=1),
    )
    monkeypatch.setattr(
        context.source_system,
        "list_time_series",
        lambda _component, name=None, **_kwargs: [source_ts] if name == "inflow" else [],
    )

    context.target_system.has_time_series = lambda *_args, **_kwargs: False
    added: list[tuple[object, object, dict]] = []
    context.target_system.add_time_series = lambda ts, comp, **features: added.append((ts, comp, features))

    getters_utils._attach_hydro_reservoir_inflow_to_generator_budget(
        context, source_generator, target_generator
    )

    assert len(added) == 1
    ts, comp, features = added[0]
    assert comp.name == "H1"
    assert ts.name == "hydro_budget"
    assert ts.resolution == timedelta(days=7)
    assert list(ts.data) == [0.168, 0.168, 0.064]
    assert features == {"scenario": "base"}


def test_attach_hydro_reservoir_inflow_to_pumped_hydro_generator_budget(context, monkeypatch):
    import r2x_sienna_to_plexos.getters as getters_mod

    class PumpTurbine:
        pass

    monkeypatch.setattr(getters_utils, "HydroPumpTurbine", PumpTurbine)
    monkeypatch.setattr(getters_utils, "HydroTurbine", type("HydroTurbine", (), {}))

    source_generator = PumpTurbine()
    source_generator.name = "PUMP_HYDRO"
    source_generator.rating = 1.0
    source_generator.base_power = 100.0
    target_generator = PLEXOSGenerator(name="PUMP_HYDRO")
    reservoir = types.SimpleNamespace(name="RESERVOIR", level_data_type="ENERGY")

    monkeypatch.setattr(
        getters_mod,
        "_build_reservoir_by_turbine_index",
        lambda _ctx: {"PUMP_HYDRO": reservoir},
    )
    monkeypatch.setattr(context.source_system.time_series, "has_time_series", lambda _component: True)
    metadata = [types.SimpleNamespace(name="inflow", features={})]
    monkeypatch.setattr(
        context.source_system.time_series,
        "list_time_series_metadata",
        lambda _component: metadata,
    )
    source_ts = types.SimpleNamespace(
        name="inflow",
        data=[1.0] * 336,
        initial_timestamp=datetime(2025, 1, 1),
        resolution=timedelta(hours=1),
    )
    monkeypatch.setattr(
        context.source_system,
        "list_time_series",
        lambda _component, name=None, **_kwargs: [source_ts] if name == "inflow" else [],
    )

    added: list[tuple[object, object, dict]] = []
    context.target_system.has_time_series = lambda *_args, **_kwargs: False
    context.target_system.add_time_series = lambda ts, comp, **features: added.append((ts, comp, features))

    getters_utils._attach_hydro_reservoir_inflow_to_generator_budget(
        context, source_generator, target_generator
    )

    assert len(added) == 1
    ts, component, _features = added[0]
    assert component is target_generator
    assert ts.name == "hydro_budget"
    assert ts.resolution == timedelta(days=7)
    assert list(ts.data) == [0.168, 0.168]


def test_attach_hydro_reservoir_inflow_to_generator_budget_skips_volume_data(context, monkeypatch):
    import r2x_sienna_to_plexos.getters as getters_mod

    monkeypatch.setattr(getters_utils, "HydroTurbine", object)
    monkeypatch.setattr(getters_utils, "HydroPumpTurbine", type("HydroPumpTurbine", (), {}))

    source_generator = types.SimpleNamespace(name="H_VOLUME", rating=0.0, base_power=1.0)
    target_generator = PLEXOSGenerator(name="H_VOLUME")
    reservoir = types.SimpleNamespace(name="R_VOLUME", level_data_type="USABLE_VOLUME")

    monkeypatch.setattr(
        getters_mod,
        "_build_reservoir_by_turbine_index",
        lambda _ctx: {"H_VOLUME": reservoir},
    )
    monkeypatch.setattr(context.source_system.time_series, "has_time_series", lambda _component: True)
    monkeypatch.setattr(
        context.source_system.time_series,
        "list_time_series_metadata",
        lambda _component: pytest.fail("volume inflow must not be interpreted as energy"),
    )

    added = []
    context.target_system.add_time_series = lambda *args, **kwargs: added.append((args, kwargs))

    getters_utils._attach_hydro_reservoir_inflow_to_generator_budget(
        context, source_generator, target_generator
    )

    assert added == []


def test_attach_hydro_reservoir_inflow_to_generator_budget_skips_nonzero_rating(context, monkeypatch):
    import r2x_sienna_to_plexos.getters as getters_mod

    monkeypatch.setattr(getters_utils, "HydroTurbine", object)
    monkeypatch.setattr(getters_utils, "HydroPumpTurbine", type("HydroPumpTurbine", (), {}))

    source_generator = types.SimpleNamespace(name="H2", rating=2.0, base_power=100.0)
    target_generator = PLEXOSGenerator(name="H2")

    monkeypatch.setattr(getters_mod, "_build_reservoir_by_turbine_index", lambda _ctx: {"H2": object()})
    monkeypatch.setattr(context.source_system.time_series, "has_time_series", lambda _component: True)

    added = []
    context.target_system.add_time_series = lambda *args, **kwargs: added.append((args, kwargs))

    getters_utils._attach_hydro_reservoir_inflow_to_generator_budget(
        context, source_generator, target_generator
    )

    assert added == []


def test_ensure_membership_deduplicates_existing_membership(context):
    parent = PLEXOSGenerator(name="PARENT_GEN")
    child = PLEXOSNode(name="CHILD_NODE")
    context.target_system.add_component(parent)
    context.target_system.add_component(child)

    getters_utils._ensure_membership(context, parent, child, CollectionEnum.Nodes)
    getters_utils._ensure_membership(context, parent, child, CollectionEnum.Nodes)

    memberships = context.target_system.get_supplemental_attributes_with_component(child, PLEXOSMembership)
    assert len([m for m in memberships if m.collection == CollectionEnum.Nodes]) == 1


def test_attach_reservoir_time_series_scales_max_active_power_from_turbine_limits(context, monkeypatch):
    storage = PLEXOSStorage(name="Plant_Reservoir_head")
    context.target_system.add_component(storage)

    reservoir = types.SimpleNamespace(name="Plant_Reservoir", ext={})
    turbine = types.SimpleNamespace(name="Plant_Turbine", active_power_limits={"max": 2.0}, base_power=50.0)
    source_ts = types.SimpleNamespace(
        name="max_active_power",
        data=[0.5, 1.0],
        initial_timestamp=datetime(2025, 1, 1),
        resolution=timedelta(hours=1),
        features={},
    )

    def source_get_components(comp_type):
        name = getattr(comp_type, "__name__", "")
        if name == "HydroReservoir":
            return [reservoir]
        if name == "HydroTurbine":
            return [turbine]
        return []

    context.source_system.get_components = source_get_components
    monkeypatch.setattr(context.source_system.time_series, "has_time_series", lambda _component: True)
    monkeypatch.setattr(context.source_system, "list_time_series", lambda _component: [source_ts])
    context.target_system.has_time_series = lambda *_args, **_kwargs: False

    attached = []
    context.target_system.add_time_series = lambda ts, *_args, **_kwargs: attached.append(ts)

    monkeypatch.setattr(getters_utils, "resolve_base_power", lambda _component: 50.0)

    getters_utils._attach_reservoir_time_series_to_storage(context, storage.name, storage)

    assert len(attached) == 1
    assert list(attached[0].data) == [50.0, 100.0]


def test_head_tail_memberships_from_ext_plants_and_fallback_name_matching(context, monkeypatch):
    import r2x_sienna_to_plexos.getters as getters_mod

    monkeypatch.setattr(
        getters_mod,
        "_build_generator_display_name_index",
        lambda _ctx: {
            "T1": "GEN_T1",
            "GEN_T1": "GEN_T1",
            "Fallback_head": "Fallback_head",
            "Fallback_tail": "Fallback_tail",
        },
    )

    reservoir = types.SimpleNamespace(name="ReservoirA", ext={"plant_name": "PlantA", "plants": ["T1"]})
    turbine = types.SimpleNamespace(name="T1", reservoirs=[])

    def source_get_components(comp_type):
        name = getattr(comp_type, "__name__", "")
        if name == "HydroReservoir":
            return [reservoir]
        if name == "HydroPumpTurbine":
            return [turbine]
        if name == "HydroPumpedStorage":
            return [
                types.SimpleNamespace(name="GEN_T1"),
                types.SimpleNamespace(name="Fallback_head"),
                types.SimpleNamespace(name="Fallback_tail"),
            ]
        return []

    context.source_system.get_components = source_get_components

    gen_t1 = PLEXOSGenerator(name="GEN_T1")
    gen_fallback_head = PLEXOSGenerator(name="Fallback_head")
    gen_fallback_tail = PLEXOSGenerator(name="Fallback_tail")
    storage_head = PLEXOSStorage(name="PlantA_head")
    storage_tail = PLEXOSStorage(name="PlantA_tail")
    fallback_head = PLEXOSStorage(name="Fallback_head")
    fallback_tail = PLEXOSStorage(name="Fallback_tail")

    for component in [
        gen_t1,
        gen_fallback_head,
        gen_fallback_tail,
        storage_head,
        storage_tail,
        fallback_head,
        fallback_tail,
    ]:
        context.target_system.add_component(component)

    monkeypatch.setattr(
        getters_utils, "_attach_reservoir_time_series_to_storage", lambda *_args, **_kwargs: None
    )

    getters_utils.ensure_head_storage_generator_membership(context)
    getters_utils.ensure_tail_storage_generator_membership(context)

    head_memberships = context.target_system.get_supplemental_attributes_with_component(
        gen_t1, PLEXOSMembership
    )
    assert any(
        m.collection == CollectionEnum.HeadStorage and m.child_object.name == "PlantA_head"
        for m in head_memberships
    )

    tail_memberships = context.target_system.get_supplemental_attributes_with_component(
        gen_t1, PLEXOSMembership
    )
    assert any(
        m.collection == CollectionEnum.TailStorage and m.child_object.name == "PlantA_tail"
        for m in tail_memberships
    )

    fallback_h = context.target_system.get_supplemental_attributes_with_component(
        gen_fallback_head, PLEXOSMembership
    )
    assert any(m.collection == CollectionEnum.HeadStorage for m in fallback_h)

    fallback_t = context.target_system.get_supplemental_attributes_with_component(
        gen_fallback_tail, PLEXOSMembership
    )
    assert any(m.collection == CollectionEnum.TailStorage for m in fallback_t)


def test_generator_node_memberships_deduplicate_same_target_node(context, monkeypatch):
    import r2x_sienna_to_plexos.getters as getters_mod
    import r2x_sienna_to_plexos.getters_mappings as mappings_mod

    monkeypatch.setattr(
        getters_mod, "_build_generator_display_name_index", lambda _ctx: {"SRC1": "GEN_A", "SRC2": "GEN_A"}
    )
    monkeypatch.setattr(mappings_mod, "SOURCE_GENERATOR_TYPES", [dict])

    bus = types.SimpleNamespace(name="N1")
    src1 = types.SimpleNamespace(name="SRC1", bus=bus)
    src2 = types.SimpleNamespace(name="SRC2", bus=bus)
    context.source_system.get_components = lambda comp_type: [src1, src2] if comp_type is dict else []

    context.target_system.add_component(PLEXOSGenerator(name="GEN_A"))
    context.target_system.add_component(PLEXOSNode(name="N1"))

    getters_utils.ensure_generator_node_memberships(context)

    gen = context.target_system.get_component(PLEXOSGenerator, "GEN_A")
    memberships = context.target_system.get_supplemental_attributes_with_component(gen, PLEXOSMembership)
    assert len([m for m in memberships if m.collection == CollectionEnum.Nodes]) == 1


def test_ray_cast_point_in_ring_inside():
    ring = [[0.0, 0.0], [2.0, 0.0], [2.0, 2.0], [0.0, 2.0], [0.0, 0.0]]
    assert getters_utils._ray_cast_point_in_ring(1.0, 1.0, ring) is True


def test_ray_cast_point_in_ring_outside():
    ring = [[0.0, 0.0], [2.0, 0.0], [2.0, 2.0], [0.0, 2.0], [0.0, 0.0]]
    assert getters_utils._ray_cast_point_in_ring(3.0, 3.0, ring) is False


def test_point_in_multipolygon_inside_no_holes():
    outer = [[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0], [0.0, 0.0]]
    assert getters_utils._point_in_multipolygon(2.0, 2.0, [[outer]]) is True


def test_point_in_multipolygon_outside():
    outer = [[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0], [0.0, 0.0]]
    assert getters_utils._point_in_multipolygon(5.0, 5.0, [[outer]]) is False


def test_point_in_multipolygon_point_in_hole_returns_false():
    outer = [[0.0, 0.0], [6.0, 0.0], [6.0, 6.0], [0.0, 6.0], [0.0, 0.0]]
    hole = [[2.0, 2.0], [4.0, 2.0], [4.0, 4.0], [2.0, 4.0], [2.0, 2.0]]
    assert getters_utils._point_in_multipolygon(3.0, 3.0, [[outer, hole]]) is False


def test_point_in_multipolygon_outside_hole_is_true():
    outer = [[0.0, 0.0], [6.0, 0.0], [6.0, 6.0], [0.0, 6.0], [0.0, 0.0]]
    hole = [[2.0, 2.0], [4.0, 2.0], [4.0, 4.0], [2.0, 4.0], [2.0, 2.0]]
    assert getters_utils._point_in_multipolygon(0.5, 0.5, [[outer, hole]]) is True


def test_get_bus_coordinates_returns_none_for_unregistered_bus(context):
    # Passing a plain object: get_supplemental_attributes_with_component will either
    # raise or return empty → _get_bus_coordinates returns None (covers line 357)
    result = getters_utils._get_bus_coordinates(object(), context)
    assert result is None


def test_count_iso_rto_buses_no_coords(context, monkeypatch):
    outer = [[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0], [0.0, 0.0]]
    monkeypatch.setattr(getters_utils, "_load_iso_rto_polygons", lambda: {"test_rto": [[outer]]})
    # bus with no geo info → _get_bus_coordinates returns None → loop continues without match
    result = getters_utils._count_iso_rto_for_buses([object()], context)
    assert result == {}


def test_count_iso_rto_buses_with_match(context, monkeypatch):
    outer = [[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0], [0.0, 0.0]]
    monkeypatch.setattr(getters_utils, "_load_iso_rto_polygons", lambda: {"test_rto": [[outer]]})
    monkeypatch.setattr(getters_utils, "_get_bus_coordinates", lambda bus, ctx: (2.0, 2.0))
    result = getters_utils._count_iso_rto_for_buses([object()], context)
    assert result == {"test_rto": 1}


def test_resolve_iso_rto_for_buses_returns_max(context, monkeypatch):
    monkeypatch.setattr(
        getters_utils,
        "_count_iso_rto_for_buses",
        lambda buses, ctx: {"ercot": 5, "miso": 2},
    )
    result = getters_utils._resolve_iso_rto_for_buses([object()], context)
    assert result == "ercot"


def test_resolve_iso_rto_for_buses_empty_returns_none(context, monkeypatch):
    monkeypatch.setattr(
        getters_utils,
        "_count_iso_rto_for_buses",
        lambda buses, ctx: {},
    )
    result = getters_utils._resolve_iso_rto_for_buses([], context)
    assert result is None


def test_resolve_iso_rto_description_sorted_join(context, monkeypatch):
    monkeypatch.setattr(
        getters_utils,
        "_count_iso_rto_for_buses",
        lambda buses, ctx: {"miso": 1, "ercot": 2},
    )
    result = getters_utils._resolve_iso_rto_description_for_buses([object()], context)
    assert result == "ercot, miso"


def test_resolve_iso_rto_description_empty_returns_none(context, monkeypatch):
    monkeypatch.setattr(
        getters_utils,
        "_count_iso_rto_for_buses",
        lambda buses, ctx: {},
    )
    result = getters_utils._resolve_iso_rto_description_for_buses([], context)
    assert result is None


def test_bus_to_area_name_returns_str_for_non_area():
    bus = types.SimpleNamespace(area="my_area_string")
    result = getters_utils._bus_to_area_name(bus)
    assert result == "my_area_string"


def test_bus_to_area_name_returns_none_when_no_area():
    bus = types.SimpleNamespace(area=None)
    result = getters_utils._bus_to_area_name(bus)
    assert result is None


def test_ensure_zone_consolidation_no_zones_early_return(context):
    """When target system has no PLEXOSZone components the function returns early."""
    getters_utils.ensure_zone_consolidation(context)
    # No zones means get_components(PLEXOSZone) is empty → early return without error


def test_ensure_zone_consolidation_only_fallback_logs_and_skips(context):
    """When all zones have category 'zones', no consolidation is performed."""
    from r2x_plexos.models import PLEXOSZone

    z1 = PLEXOSZone(name="lz_1", category="zones", units=1.0)
    context.target_system.add_component(z1)

    getters_utils.ensure_zone_consolidation(context)
    # Function logs a warning and returns; original zone remains
    zones = list(context.target_system.get_components(PLEXOSZone))
    assert any(z.name == "lz_1" for z in zones)


def test_ensure_zone_consolidation_merges_iso_rto_zones(context):
    """Zones sharing an ISO/RTO category are merged into one canonical zone."""
    from r2x_plexos.models import PLEXOSZone

    # Two zones with ISO/RTO category + one fallback zone
    z1 = PLEXOSZone(name="lz_houston", category="ercot", units=1.0)
    z2 = PLEXOSZone(name="lz_dallas", category="ercot", units=1.0)
    z_fb = PLEXOSZone(name="lz_fallback", category="zones", units=1.0)
    context.target_system.add_component(z1)
    context.target_system.add_component(z2)
    context.target_system.add_component(z_fb)

    # Add nodes and wire them to zones
    n1 = PLEXOSNode(name="N1")
    n2 = PLEXOSNode(name="N2")
    n3 = PLEXOSNode(name="N3")
    context.target_system.add_component(n1)
    context.target_system.add_component(n2)
    context.target_system.add_component(n3)

    getters_utils._ensure_membership(context, n1, z1, CollectionEnum.Zone)
    getters_utils._ensure_membership(context, n2, z2, CollectionEnum.Zone)
    getters_utils._ensure_membership(context, n3, z_fb, CollectionEnum.Zone)

    getters_utils.ensure_zone_consolidation(context)

    # After consolidation a canonical "ercot" zone must exist
    zones = list(context.target_system.get_components(PLEXOSZone))
    zone_names = {z.name for z in zones}
    assert "ercot" in zone_names

    # All nodes must have at least one Zone membership pointing to the canonical zone
    canonical = next(z for z in zones if z.name == "ercot")
    for node in [n1, n2, n3]:
        mems = context.target_system.get_supplemental_attributes_with_component(node, PLEXOSMembership)
        zone_mems = [m for m in mems if m.collection == CollectionEnum.Zone]
        assert any(m.child_object is canonical or m.parent_object is canonical for m in zone_mems)
