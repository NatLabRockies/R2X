"""End-to-end tests for the sienna_to_plexos translation entry point."""

from __future__ import annotations

import logging
import math
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

import pytest
import r2x_sienna_to_plexos.translation as translation_module
from infrasys import SingleTimeSeries
from infrasys.cost_curves import FuelCurve, UnitSystem
from infrasys.function_data import LinearFunctionData, PiecewiseStepData
from infrasys.value_curves import IncrementalCurve, InputOutputCurve
from plexosdb import CollectionEnum
from r2x_plexos.models import (
    PLEXOSBattery,
    PLEXOSGenerator,
    PLEXOSInterface,
    PLEXOSLine,
    PLEXOSMembership,
    PLEXOSNode,
    PLEXOSReserve,
    PLEXOSTransformer,
)
from r2x_sienna.models import (
    ACBus,
    Arc,
    Area,
    EnergyReservoirStorage,
    HydroDispatch,
    Line,
    MonitoredLine,
    PhaseShiftingTransformer,
    PhaseShiftingTransformer3W,
    RenewableDispatch,
    Source,
    TapTransformer,
    ThermalStandard,
    Transformer2W,
    Transformer3W,
    TransmissionInterface,
    VariableReserve,
)
from r2x_sienna.models.costs import ImportExportCost, RenewableGenerationCost, ThermalGenerationCost
from r2x_sienna.models.enums import (
    ACBusTypes,
    PrimeMoversType,
    StorageTechs,
    ThermalFuels,
)
from r2x_sienna.models.named_tuples import FromTo_ToFrom, InputOutput, MinMax, UpDown
from r2x_sienna.units import Voltage
from r2x_sienna_to_plexos.plugin_config import SiennaToPlexosConfig
from r2x_sienna_to_plexos.translation import sienna_to_plexos

from r2x_core import System


def _build_source_system():
    """Build a minimal Sienna source system with typical components."""
    source = System(name="sienna-source", auto_add_composed_components=True)

    area = Area(name="A1", category="region")
    source.add_component(area)

    bus1 = ACBus(name="Bus-1", base_voltage=138.0, bustype=ACBusTypes.SLACK, number=1, area=area)
    bus2 = ACBus(name="Bus-2", base_voltage=138.0, number=2, area=area)
    source.add_component(bus1)
    source.add_component(bus2)

    arc = Arc(from_to=bus1, to_from=bus2)
    source.add_component(arc)

    line = Line(
        name="Line-1-2",
        rating=100.0,
        r=0.01,
        x=0.1,
        arc=arc,
        b=FromTo_ToFrom(from_to=0.0, to_from=0.0),
        active_power_flow=0.0,
        reactive_power_flow=0.0,
        angle_limits=MinMax(min=-0.03, max=0.03),
    )
    source.add_component(line)

    thermal = ThermalStandard(
        name="THERM1",
        bus=bus1,
        active_power=0.0,
        reactive_power=0.0,
        rating=100.0,
        base_power=100.0,
        must_run=False,
        status=True,
        time_at_status=0.0,
        active_power_limits=MinMax(min=20.0, max=100.0),
        ramp_limits=None,
        time_limits=UpDown(up=2.0, down=1.0),
        prime_mover_type=PrimeMoversType.CC,
        fuel=ThermalFuels.NATURAL_GAS,
        operation_cost=ThermalGenerationCost(
            variable=FuelCurve(
                value_curve=InputOutputCurve(
                    function_data=LinearFunctionData(proportional_term=9.5, constant_term=0.0),
                ),
                fuel_cost=2.5,
                power_units=UnitSystem.NATURAL_UNITS,
            ),
        ),
    )
    source.add_component(thermal)

    solar = RenewableDispatch(
        name="SOLAR1",
        bus=bus2,
        base_power=100.0,
        rating=50.0,
        active_power=0.0,
        reactive_power=0.0,
        prime_mover_type=PrimeMoversType.PVe,
        power_factor=1.0,
        operation_cost=RenewableGenerationCost(),
    )
    source.add_component(solar)

    battery = EnergyReservoirStorage(
        name="BAT1",
        available=True,
        bus=bus2,
        prime_mover_type=PrimeMoversType.BA,
        storage_technology_type=StorageTechs.OTHER_CHEM,
        storage_capacity=200.0,
        storage_level_limits=MinMax(min=0.1, max=0.9),
        initial_storage_capacity_level=0.5,
        rating=50.0,
        active_power=0.0,
        input_active_power_limits=MinMax(min=0.0, max=50.0),
        output_active_power_limits=MinMax(min=0.0, max=50.0),
        efficiency=InputOutput(input=0.95, output=0.95),
        reactive_power=0.0,
        reactive_power_limits=MinMax(min=-10.0, max=10.0),
        base_power=50.0,
        conversion_factor=1.0,
        storage_target=0.5,
        cycle_limits=5000,
    )
    source.add_component(battery)

    reserve = VariableReserve(
        name="SPIN1",
        reserve_type="SPINNING",
        direction="UP",
        duration=3600.0,
        requirement=100.0,
    )
    source.add_component(reserve)

    interface = TransmissionInterface(
        name="IF_A1",
        active_power_flow_limits=MinMax(min=-200.0, max=200.0),
        direction_mapping={"Line-1-2": 1},
    )
    source.add_component(interface)

    return source


def test_sienna_to_plexos_returns_system():
    source = _build_source_system()
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    assert isinstance(result, System)
    assert result.name == "PLEXOS"


@pytest.mark.parametrize("maximum", [0.8, 0.0])
def test_generator_max_capacity_uses_active_power_limit(tmp_path, maximum):
    from r2x_plexos import PLEXOSConfig, PLEXOSExporter

    from r2x_core import PluginContext

    source = _build_source_system()
    generator = source.get_component(ThermalStandard, "THERM1")
    generator.rating = 1.2
    generator.active_power_limits = MinMax(min=0.0, max=maximum)

    target = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    translated = target.get_component(PLEXOSGenerator, "THERM1")
    assert translated.max_capacity == pytest.approx(maximum * 100.0)
    assert translated.min_stable_level == pytest.approx(50.0 if maximum else 0.0)
    assert translated.rating == pytest.approx(120.0)
    assert generator.active_power_limits.max == maximum

    PLEXOSExporter.from_context(
        PluginContext(system=target, config=PLEXOSConfig(horizon_year=2030, output_path=str(tmp_path)))
    ).on_export().unwrap()
    root = ET.parse(next(tmp_path.glob("*.xml"))).getroot()
    ns = {"p": "http://tempuri.org/MasterDataSet.xsd"}
    generator_ids = {
        obj.findtext("p:object_id", namespaces=ns)
        for obj in root.findall("p:t_object", ns)
        if obj.findtext("p:name", namespaces=ns) == "THERM1"
    }
    memberships = [
        member
        for member in root.findall("p:t_membership", ns)
        if member.findtext("p:child_object_id", namespaces=ns) in generator_ids
    ]
    membership_ids = {member.findtext("p:membership_id", namespaces=ns) for member in memberships}
    collection_ids = {member.findtext("p:collection_id", namespaces=ns) for member in memberships}
    properties = {
        prop.findtext("p:property_id", namespaces=ns): prop.findtext("p:name", namespaces=ns)
        for prop in root.findall("p:t_property", ns)
    }
    values = {
        properties[data.findtext("p:property_id", namespaces=ns)]: float(
            data.findtext("p:value", namespaces=ns)
        )
        for data in root.findall("p:t_data", ns)
        if data.findtext("p:membership_id", namespaces=ns) in membership_ids
        and properties.get(data.findtext("p:property_id", namespaces=ns))
        in {"Max Capacity", "Rating", "Min Stable Level"}
    }
    for property_name in ("Max Capacity", "Min Stable Level"):
        if property_name in values:
            continue
        defaults = [
            float(prop.findtext("p:default_value", namespaces=ns))
            for prop in root.findall("p:t_property", ns)
            if prop.findtext("p:name", namespaces=ns) == property_name
            and prop.findtext("p:collection_id", namespaces=ns) in collection_ids
        ]
        assert defaults == [0.0]
        values[property_name] = defaults[0]
    assert values == {
        "Max Capacity": maximum * 100.0,
        "Rating": 120.0,
        "Min Stable Level": 50.0 if maximum else 0.0,
    }


@pytest.mark.parametrize(("minimum", "maximum"), [(1.2, 0.8), (0.02, 0.0), (0.01, 0.00004)])
def test_generator_minimum_does_not_exceed_translated_maximum(minimum, maximum):
    source = _build_source_system()
    generator = source.get_component(ThermalStandard, "THERM1")
    generator.active_power_limits = MinMax(min=minimum, max=maximum)

    translated = sienna_to_plexos(source, config=SiennaToPlexosConfig()).get_component(
        PLEXOSGenerator, "THERM1"
    )

    assert translated.max_capacity == pytest.approx(round(maximum * 100.0, 2))
    assert translated.min_stable_level == pytest.approx(translated.max_capacity)


@pytest.mark.parametrize("angle", [-0.25, 0.0, 0.25])
def test_two_winding_tap_and_phase_are_translated(angle):
    source = _build_source_system()
    arc = source.get_component(Line, "Line-1-2").arc
    source.add_component(TapTransformer.example().model_copy(update={"name": "TAP", "arc": arc, "tap": 1.07}))
    source.add_component(
        PhaseShiftingTransformer.example().model_copy(
            update={"name": "PHASE", "arc": arc, "tap": 0.92, chr(0x03B1): angle}
        )
    )
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    assert result.get_component(PLEXOSTransformer, "TAP").ac_tap_ratio == pytest.approx(1.07)
    phase = result.get_component(PLEXOSTransformer, "PHASE")
    assert phase.ac_tap_ratio == pytest.approx(0.92)
    assert phase.ac_fixed_shift_angle == pytest.approx(math.degrees(angle))


@pytest.mark.parametrize("transformer_type", [Transformer2W, TapTransformer, PhaseShiftingTransformer])
@pytest.mark.parametrize(
    ("source_base", "target_base", "expected"),
    [(200.0, 100.0, (0.01, 0.05)), (100.0, 100.0, (0.02, 0.1)), (50.0, 200.0, (0.08, 0.4))],
)
def test_two_winding_impedances_use_plexos_base(transformer_type, source_base, target_base, expected):
    source = _build_source_system()
    transformer = transformer_type.example().model_copy(
        update={
            "name": "TWO-WINDING",
            "arc": source.get_component(Line, "Line-1-2").arc,
            "base_power": source_base,
            "r": 0.02,
            "x": 0.1,
        }
    )
    source.add_component(transformer)

    target = sienna_to_plexos(source, config=SiennaToPlexosConfig(plexos_mva_base=target_base))

    translated = target.get_component(PLEXOSTransformer, "TWO-WINDING")
    assert translated.resistance == pytest.approx(expected[0])
    assert translated.reactance == pytest.approx(expected[1])
    assert (transformer.r, transformer.x) == (0.02, 0.1)


@pytest.mark.parametrize("transformer_type", [Transformer2W, TapTransformer, PhaseShiftingTransformer])
@pytest.mark.parametrize("base", [None, 0.0, -1.0, float("nan"), float("inf")])
def test_invalid_two_winding_base_fails_before_translation(transformer_type, base, monkeypatch):
    source = _build_source_system()
    source.add_component(
        transformer_type.example().model_copy(
            update={"name": "INVALID", "arc": source.get_component(Line, "Line-1-2").arc, "base_power": base}
        )
    )
    monkeypatch.setattr(translation_module, "apply_rules_to_context", lambda *_args: pytest.fail("rules ran"))
    with pytest.raises(ValueError, match=r"INVALID.*base_power"):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())


@pytest.mark.parametrize("field", ["r", "x"])
@pytest.mark.parametrize("value", [None, float("nan"), float("inf"), 1e308])
def test_invalid_two_winding_impedance_fails_before_translation(field, value, monkeypatch):
    source = _build_source_system()
    source.add_component(
        Transformer2W.example().model_copy(
            update={
                "name": "INVALID",
                "arc": source.get_component(Line, "Line-1-2").arc,
                "base_power": 1.0,
                field: value,
            }
        )
    )
    monkeypatch.setattr(translation_module, "apply_rules_to_context", lambda *_args: pytest.fail("rules ran"))
    with pytest.raises(ValueError, match=rf"INVALID.*{field}="):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())


def test_underflowing_two_winding_impedance_fails_before_translation(monkeypatch):
    source = _build_source_system()
    source.add_component(
        Transformer2W.example().model_copy(
            update={
                "name": "INVALID",
                "arc": source.get_component(Line, "Line-1-2").arc,
                "base_power": 1e300,
                "r": 1e-300,
            }
        )
    )
    monkeypatch.setattr(translation_module, "apply_rules_to_context", lambda *_args: pytest.fail("rules ran"))
    with pytest.raises(ValueError, match=r"INVALID.*r="):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())


@pytest.mark.parametrize("transformer_type", [TapTransformer, PhaseShiftingTransformer])
@pytest.mark.parametrize("tap", [0.0, float("nan"), float("inf")])
def test_invalid_two_winding_tap_fails_before_translation(transformer_type, tap):
    source = _build_source_system()
    source.add_component(
        transformer_type.example().model_copy(
            update={"name": "INVALID", "arc": source.get_component(Line, "Line-1-2").arc, "tap": tap}
        )
    )
    with pytest.raises(ValueError, match=r"INVALID.*tap"):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())


@pytest.mark.parametrize("angle", [float("nan"), float("inf"), 1e308])
def test_invalid_phase_angle_fails_before_translation(angle):
    source = _build_source_system()
    source.add_component(
        PhaseShiftingTransformer.example().model_copy(
            update={"name": "INVALID", "arc": source.get_component(Line, "Line-1-2").arc, chr(0x03B1): angle}
        )
    )
    with pytest.raises(ValueError, match=r"INVALID.*(phase|angle)"):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())


@pytest.mark.parametrize("line_type", [Line, MonitoredLine])
def test_warns_when_nonzero_line_shunt_conductance_cannot_be_exported(line_type, caplog):
    source = _build_source_system()
    line = line_type.example().model_copy(
        update={
            "name": "SHUNT",
            "arc": source.get_component(Line, "Line-1-2").arc,
            "g": FromTo_ToFrom(from_to=0.0, to_from=0.005),
        }
    )
    source.add_component(line)
    with caplog.at_level(logging.WARNING, logger="r2x_sienna_to_plexos.translation"):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())
    assert "shunt conductance" in caplog.text
    assert "1" in caplog.text


def test_zero_line_shunt_conductance_does_not_warn(caplog):
    source = _build_source_system()
    source.get_component(Line, "Line-1-2").g = FromTo_ToFrom(from_to=0.0, to_from=0.0)
    with caplog.at_level(logging.WARNING, logger="r2x_sienna_to_plexos.translation"):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())
    assert "shunt conductance" not in caplog.text


@pytest.mark.parametrize("line_type", [Line, MonitoredLine])
@pytest.mark.parametrize(
    ("conductance", "expect_warning"),
    [
        ({"from_to": 0.0, "to_from": 0.005}, True),
        ({"from": 0.005, "to": 0.0}, True),
        ({"from_to": 0.0, "to_from": 0.0}, False),
        ({"from": 0.0, "to": 0.0}, False),
    ],
)
def test_unvalidated_line_shunt_conductance(line_type, conductance, expect_warning, caplog):
    source = _build_source_system()
    line = line_type.example().model_copy(
        update={"name": "SHUNT", "arc": source.get_component(Line, "Line-1-2").arc, "g": conductance}
    )
    source.add_component(line)

    with caplog.at_level(logging.WARNING, logger="r2x_sienna_to_plexos.translation"):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())

    assert ("shunt conductance" in caplog.text) is expect_warning


def test_unvalidated_invalid_line_shunt_conductance_fails():
    source = _build_source_system()
    line = source.get_component(Line, "Line-1-2")
    source.remove_component(line)
    source.add_component(line.model_copy(update={"g": {"from_to": 0.1}}))

    with pytest.raises(ValueError, match=r"Line-1-2.*invalid shunt conductance"):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())


@pytest.mark.parametrize("offline_bus", ["Bus-1", "Bus-2"])
def test_online_devices_on_offline_bus_export_with_zero_units(offline_bus, caplog):
    source = _build_source_system()
    source.get_component(ACBus, offline_bus).available = False
    source.add_component(
        Transformer2W.example().model_copy(
            update={"name": "TRANSFORMER", "arc": source.get_component(Line, "Line-1-2").arc}
        )
    )
    with caplog.at_level(logging.WARNING, logger="r2x_sienna_to_plexos.translation"):
        result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    assert result.get_component(PLEXOSLine, "Line-1-2").units == 0
    assert result.get_component(PLEXOSTransformer, "TRANSFORMER").units == 0
    assert result.get_component(PLEXOSGenerator, "THERM1").units == 1
    assert result.get_component(PLEXOSBattery, "BAT1").units == (0 if offline_bus == "Bus-2" else 1)
    assert source.get_component(Line, "Line-1-2").available is True
    assert "TRANSFORMER" in caplog.text and offline_bus in caplog.text


def test_offline_battery_on_online_bus_exports_zero_units():
    source = _build_source_system()
    source.get_component(EnergyReservoirStorage, "BAT1").available = False
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    assert result.get_component(PLEXOSBattery, "BAT1").units == 0


def test_three_winding_leg_on_offline_bus_exports_zero_units():
    source = System(name="source", auto_add_composed_components=True)
    star = ACBus(name="star", number=4)
    primary = ACBus(name="primary", number=1, available=False)
    secondary = ACBus(name="secondary", number=2)
    tertiary = ACBus(name="tertiary", number=3)
    source.add_component(
        Transformer3W.example().model_copy(
            update={
                "name": "three-winding",
                "star_bus": star,
                "primary_star_arc": Arc(from_to=primary, to_from=star),
                "secondary_star_arc": Arc(from_to=secondary, to_from=star),
                "tertiary_star_arc": Arc(from_to=tertiary, to_from=star),
            }
        )
    )
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    assert {t.name: t.units for t in result.get_components(PLEXOSTransformer)} == {
        "three-winding_primary": 0,
        "three-winding_secondary": 1,
        "three-winding_tertiary": 1,
    }


@pytest.mark.parametrize("transformer_type", [Transformer3W, PhaseShiftingTransformer3W])
@pytest.mark.parametrize("base_field", ["base_power_12", "base_power_23", "base_power_13"])
@pytest.mark.parametrize("invalid_base", [0.0, -1.0, float("nan"), float("inf")])
def test_sienna_to_plexos_rejects_invalid_three_winding_base(transformer_type, base_field, invalid_base):
    source = System(name="source", auto_add_composed_components=True)
    transformer = transformer_type.example().model_copy(
        update={"name": "invalid-transformer", base_field: invalid_base}
    )
    source.add_component(transformer)

    with pytest.raises(ValueError) as exc_info:
        sienna_to_plexos(source, config=SiennaToPlexosConfig())

    message = str(exc_info.value)
    assert "invalid-transformer" in message
    assert base_field in message
    assert str(invalid_base) in message


@pytest.mark.parametrize("transformer_type", [Transformer3W, PhaseShiftingTransformer3W])
@pytest.mark.parametrize(
    "impedance_field", ["r_primary", "x_primary", "r_secondary", "x_secondary", "r_tertiary", "x_tertiary"]
)
def test_sienna_to_plexos_rejects_nonfinite_three_winding_impedance(transformer_type, impedance_field):
    source = System(name="source", auto_add_composed_components=True)
    transformer = transformer_type.example().model_copy(
        update={"name": "invalid-transformer", impedance_field: float("nan")}
    )
    source.add_component(transformer)

    with pytest.raises(ValueError) as exc_info:
        sienna_to_plexos(source, config=SiennaToPlexosConfig())

    assert "invalid-transformer" in str(exc_info.value)
    assert impedance_field in str(exc_info.value)
    assert "nan" in str(exc_info.value)


@pytest.mark.parametrize("transformer_type", [Transformer3W, PhaseShiftingTransformer3W])
@pytest.mark.parametrize(
    "impedance_field", ["r_primary", "x_primary", "r_secondary", "x_secondary", "r_tertiary", "x_tertiary"]
)
@pytest.mark.parametrize("missing", [False, True])
def test_sienna_to_plexos_rejects_missing_three_winding_impedance(
    transformer_type, impedance_field, missing, monkeypatch
):
    source = System(name="source", auto_add_composed_components=True)
    transformer = transformer_type.example().model_copy(
        update={"name": "invalid-transformer", impedance_field: None}
    )
    source.add_component(transformer)
    if missing:
        delattr(transformer, impedance_field)
    monkeypatch.setattr(
        translation_module,
        "apply_rules_to_context",
        lambda context: pytest.fail("Translation rules ran before impedance validation"),
    )

    with pytest.raises(ValueError) as exc_info:
        sienna_to_plexos(source, config=SiennaToPlexosConfig())

    assert "invalid-transformer" in str(exc_info.value)
    assert f"{impedance_field}=None" in str(exc_info.value)


@pytest.mark.parametrize("transformer_type", [Transformer3W, PhaseShiftingTransformer3W])
@pytest.mark.parametrize(
    "impedance_field", ["r_primary", "x_primary", "r_secondary", "x_secondary", "r_tertiary", "x_tertiary"]
)
def test_sienna_to_plexos_rejects_converted_impedance_overflow(
    transformer_type, impedance_field, monkeypatch
):
    source = System(name="source", auto_add_composed_components=True)
    transformer = transformer_type.example().model_copy(
        update={
            "name": "overflow-transformer",
            "base_power_12": 1.0,
            "base_power_23": 1.0,
            "base_power_13": 1.0,
            impedance_field: 1e308,
        }
    )
    source.add_component(transformer)
    monkeypatch.setattr(
        translation_module,
        "apply_rules_to_context",
        lambda context: pytest.fail("Translation rules ran before impedance overflow validation"),
    )

    with pytest.raises(ValueError) as exc_info:
        sienna_to_plexos(source, config=SiennaToPlexosConfig())

    assert "overflow-transformer" in str(exc_info.value)
    assert impedance_field in str(exc_info.value)
    assert "1e+308" in str(exc_info.value)


@pytest.mark.parametrize("transformer_type", [Transformer3W, PhaseShiftingTransformer3W])
def test_sienna_to_plexos_translates_large_finite_three_winding_impedance(transformer_type):
    source = System(name="source", auto_add_composed_components=True)
    source.add_component(
        transformer_type.example().model_copy(update={"name": "large-transformer", "r_primary": 1e307})
    )

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    primary = result.get_component(PLEXOSTransformer, "large-transformer_primary")

    assert primary.resistance == pytest.approx(1e307)


def test_sienna_to_plexos_rejects_converted_impedance_underflow(monkeypatch):
    source = System(name="source", auto_add_composed_components=True)
    source.add_component(
        Transformer3W.example().model_copy(
            update={"name": "underflow-transformer", "base_power_12": 1e300, "r_primary": 1e-300}
        )
    )
    monkeypatch.setattr(
        translation_module,
        "apply_rules_to_context",
        lambda context: pytest.fail("Translation rules ran before impedance underflow validation"),
    )

    with pytest.raises(ValueError, match=r"underflow-transformer.*r_primary"):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())


def test_three_winding_validation_precedes_rule_application(monkeypatch):
    source = System(name="source", auto_add_composed_components=True)
    source.add_component(
        Transformer3W.example().model_copy(update={"name": "invalid-transformer", "base_power_13": 0.0})
    )
    monkeypatch.setattr(
        translation_module,
        "apply_rules_to_context",
        lambda context: pytest.fail("Translation rules ran before transformer validation"),
    )

    with pytest.raises(ValueError, match="invalid-transformer"):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())


@pytest.mark.parametrize("transformer_type", [Transformer3W, PhaseShiftingTransformer3W])
@pytest.mark.parametrize("offline_winding", [None, "primary", "secondary", "tertiary", "all"])
def test_sienna_to_plexos_translates_valid_three_winding_transformer(transformer_type, offline_winding):
    source = System(name="source", auto_add_composed_components=True)
    star = ACBus(name="star", number=4)
    primary = ACBus(name="primary-terminal", number=1)
    secondary = ACBus(name="secondary-terminal", number=2)
    tertiary = ACBus(name="tertiary-terminal", number=3)
    source.add_component(
        transformer_type.example().model_copy(
            update={
                "name": "valid-transformer",
                "star_bus": star,
                "available": offline_winding != "all",
                "available_primary": offline_winding != "primary",
                "available_secondary": offline_winding != "secondary",
                "available_tertiary": offline_winding != "tertiary",
                "primary_star_arc": Arc(from_to=primary, to_from=star),
                "secondary_star_arc": Arc(from_to=secondary, to_from=star),
                "tertiary_star_arc": Arc(from_to=tertiary, to_from=star),
            }
        )
    )

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    windings = {item.name: item for item in result.get_components(PLEXOSTransformer)}
    assert set(windings) == {
        "valid-transformer_primary",
        "valid-transformer_secondary",
        "valid-transformer_tertiary",
    }
    for arm in ("primary", "secondary", "tertiary"):
        winding = windings[f"valid-transformer_{arm}"]
        assert winding.units == (0 if offline_winding in (arm, "all") else 1)
        memberships = [
            (membership.collection, membership.child_object.name)
            for membership in result.get_supplemental_attributes_with_component(winding, PLEXOSMembership)
            if membership.parent_object == winding
            and membership.collection in (CollectionEnum.NodeFrom, CollectionEnum.NodeTo)
        ]
        assert len(memberships) == 2
        assert set(memberships) == {
            (CollectionEnum.NodeFrom, f"{arm}-terminal"),
            (CollectionEnum.NodeTo, "star"),
        }


def test_offline_three_winding_leg_is_written_to_xml(tmp_path):
    from r2x_plexos import PLEXOSConfig, PLEXOSExporter

    from r2x_core import PluginContext

    source = System(name="source", auto_add_composed_components=True)
    star = ACBus(name="star", number=4)
    terminals = [ACBus(name=name, number=index) for index, name in enumerate(("p", "s", "t"), 1)]
    source.add_component(
        Transformer3W.example().model_copy(
            update={
                "name": "three-winding",
                "star_bus": star,
                "available_secondary": False,
                "primary_star_arc": Arc(from_to=terminals[0], to_from=star),
                "secondary_star_arc": Arc(from_to=terminals[1], to_from=star),
                "tertiary_star_arc": Arc(from_to=terminals[2], to_from=star),
            }
        )
    )
    target = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    PLEXOSExporter.from_context(
        PluginContext(system=target, config=PLEXOSConfig(horizon_year=2030, output_path=str(tmp_path)))
    ).on_export().unwrap()

    root = ET.parse(next(tmp_path.glob("*.xml"))).getroot()
    ns = {"p": "http://tempuri.org/MasterDataSet.xsd"}
    objects = {
        obj.findtext("p:object_id", namespaces=ns): obj.findtext("p:name", namespaces=ns)
        for obj in root.findall("p:t_object", ns)
    }
    memberships = {
        member.findtext("p:membership_id", namespaces=ns): objects.get(
            member.findtext("p:child_object_id", namespaces=ns)
        )
        for member in root.findall("p:t_membership", ns)
    }
    units_ids = {
        prop.findtext("p:property_id", namespaces=ns)
        for prop in root.findall("p:t_property", ns)
        if prop.findtext("p:name", namespaces=ns) == "Units"
    }
    units = {
        memberships[data.findtext("p:membership_id", namespaces=ns)]: float(
            data.findtext("p:value", namespaces=ns)
        )
        for data in root.findall("p:t_data", ns)
        if data.findtext("p:membership_id", namespaces=ns) in memberships
        and data.findtext("p:property_id", namespaces=ns) in units_ids
        and memberships[data.findtext("p:membership_id", namespaces=ns)]
        in {"three-winding_primary", "three-winding_secondary", "three-winding_tertiary"}
    }
    assert units == {"three-winding_primary": 1, "three-winding_secondary": 0, "three-winding_tertiary": 1}


def test_sienna_to_plexos_persists_supplemental_attributes(tmp_path):
    result = sienna_to_plexos(_build_source_system(), config=SiennaToPlexosConfig())
    result.to_json(tmp_path / "system.json")

    loaded = System.from_json(tmp_path / "system.json")
    assert loaded.get_num_supplemental_attributes() == result.get_num_supplemental_attributes()


def test_sienna_to_plexos_translates_buses_to_nodes():
    source = _build_source_system()
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    nodes = list(result.get_components(PLEXOSNode))
    node_names = {n.name for n in nodes}
    assert "Bus-1" in node_names
    assert "Bus-2" in node_names


@pytest.mark.parametrize(
    ("base_voltage", "magnitude", "expected_voltage"),
    [(15.75, 1.0234, 15.75), (Voltage(15750.0, "V"), 0.0, 15.75)],
)
def test_sienna_to_plexos_preserves_bus_voltage(base_voltage, magnitude, expected_voltage):
    source = System(name="source", auto_add_composed_components=True)
    source.add_component(ACBus(name="BUS", number=1, base_voltage=base_voltage, magnitude=magnitude))

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    node = result.get_component(PLEXOSNode, "BUS")
    assert node.voltage == pytest.approx(expected_voltage)
    assert node.ac_voltage_magnitude == pytest.approx(magnitude)


@pytest.mark.parametrize("base_voltage", [115, 15.75])
def test_sienna_to_plexos_preserves_unvalidated_numeric_base_voltage(base_voltage):
    source = System(name="source", auto_add_composed_components=True)
    bus = ACBus(name="BUS", number=1, base_voltage=115.0).model_copy(update={"base_voltage": base_voltage})
    source.add_component(bus)

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    assert result.get_component(PLEXOSNode, "BUS").voltage == pytest.approx(base_voltage)


@pytest.mark.parametrize("magnitude", [None, float("nan"), float("inf"), -0.1])
def test_sienna_to_plexos_warns_when_bus_magnitude_cannot_be_exported(magnitude, caplog):
    source = System(name="source", auto_add_composed_components=True)
    source.add_component(
        ACBus(name="BUS", number=1, base_voltage=115.0).model_copy(update={"magnitude": magnitude})
    )

    with caplog.at_level(logging.WARNING, logger="r2x_sienna_to_plexos.getters"):
        result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    assert result.get_component(PLEXOSNode, "BUS").ac_voltage_magnitude == 1.0
    assert any("BUS" in record.message and "magnitude" in record.message for record in caplog.records)


@pytest.mark.parametrize("base_voltage", [None, 0.0, -1.0, float("inf"), float("nan")])
def test_sienna_to_plexos_warns_when_bus_base_voltage_is_missing(base_voltage, caplog):
    source = System(name="source", auto_add_composed_components=True)
    bus = ACBus(name="BUS", number=1, base_voltage=115.0, magnitude=1.02)
    source.add_component(bus.model_copy(update={"base_voltage": base_voltage}))

    with caplog.at_level(logging.WARNING, logger="r2x_sienna_to_plexos.getters"):
        result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    node = result.get_component(PLEXOSNode, "BUS")
    assert node.voltage == 0.0
    assert node.ac_voltage_magnitude == pytest.approx(1.02)
    assert any("BUS" in record.message and "base voltage" in record.message for record in caplog.records)


def test_sienna_to_plexos_writes_bus_voltage_to_xml(tmp_path):
    from r2x_plexos import PLEXOSConfig, PLEXOSExporter

    from r2x_core import PluginContext

    source = System(name="source", auto_add_composed_components=True)
    source.add_component(ACBus(name="BUS", number=1, base_voltage=15.75, magnitude=1.0234))
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    exporter = PLEXOSExporter.from_context(
        PluginContext(system=result, config=PLEXOSConfig(horizon_year=2030, output_path=str(tmp_path)))
    )
    exporter.on_export().unwrap()

    xml_path = next(tmp_path.glob("*.xml"))
    root = ET.parse(xml_path).getroot()
    ns = {"p": "http://tempuri.org/MasterDataSet.xsd"}
    objects = {
        obj.findtext("p:object_id", namespaces=ns): obj.findtext("p:name", namespaces=ns)
        for obj in root.findall("p:t_object", ns)
    }
    memberships = {
        membership.findtext("p:membership_id", namespaces=ns): membership.findtext(
            "p:collection_id", namespaces=ns
        )
        for membership in root.findall("p:t_membership", ns)
        if objects.get(membership.findtext("p:child_object_id", namespaces=ns)) == "BUS"
    }
    property_names = {
        prop.findtext("p:property_id", namespaces=ns): prop.findtext("p:name", namespaces=ns)
        for prop in root.findall("p:t_property", ns)
        if prop.findtext("p:collection_id", namespaces=ns) in memberships.values()
        and prop.findtext("p:name", namespaces=ns) in {"Voltage", "AC Voltage Magnitude"}
    }
    properties = {
        property_names[data.findtext("p:property_id", namespaces=ns)]: float(
            data.findtext("p:value", namespaces=ns)
        )
        for data in root.findall("p:t_data", ns)
        if data.findtext("p:membership_id", namespaces=ns) in memberships
        and data.findtext("p:property_id", namespaces=ns) in property_names
    }
    assert properties == {"Voltage": 15.75, "AC Voltage Magnitude": 1.0234}


def test_sienna_to_plexos_writes_transformer_tap_and_phase_to_xml(tmp_path):
    from r2x_plexos import PLEXOSConfig, PLEXOSExporter

    from r2x_core import PluginContext

    source = _build_source_system()
    arc = source.get_component(Line, "Line-1-2").arc
    source.add_component(
        Transformer2W.example().model_copy(
            update={"name": "SIMPLE", "arc": arc, "base_power": 200.0, "r": 0.02, "x": 0.1}
        )
    )
    source.add_component(
        TapTransformer.example().model_copy(
            update={"name": "TAP", "arc": arc, "tap": 1.07, "base_power": 200.0, "r": 0.02, "x": 0.1}
        )
    )
    source.add_component(
        PhaseShiftingTransformer.example().model_copy(
            update={
                "name": "PHASE",
                "arc": arc,
                "tap": 0.92,
                chr(0x03B1): -0.25,
                "base_power": 50.0,
                "r": 0.02,
                "x": 0.1,
            }
        )
    )
    target = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    PLEXOSExporter.from_context(
        PluginContext(system=target, config=PLEXOSConfig(horizon_year=2030, output_path=str(tmp_path)))
    ).on_export().unwrap()

    root = ET.parse(next(tmp_path.glob("*.xml"))).getroot()
    ns = {"p": "http://tempuri.org/MasterDataSet.xsd"}
    objects = {
        obj.findtext("p:object_id", namespaces=ns): obj.findtext("p:name", namespaces=ns)
        for obj in root.findall("p:t_object", ns)
    }
    memberships = {
        member.findtext("p:membership_id", namespaces=ns): objects.get(
            member.findtext("p:child_object_id", namespaces=ns)
        )
        for member in root.findall("p:t_membership", ns)
    }
    names = {
        prop.findtext("p:property_id", namespaces=ns): prop.findtext("p:name", namespaces=ns)
        for prop in root.findall("p:t_property", ns)
        if prop.findtext("p:name", namespaces=ns)
        in {"AC Tap Ratio", "AC Fixed Shift Angle", "Resistance", "Reactance"}
    }
    properties = {
        (memberships[data.findtext("p:membership_id", namespaces=ns)], names[prop_id]): float(
            data.findtext("p:value", namespaces=ns)
        )
        for data in root.findall("p:t_data", ns)
        if (prop_id := data.findtext("p:property_id", namespaces=ns)) in names
        and data.findtext("p:membership_id", namespaces=ns) in memberships
        and memberships[data.findtext("p:membership_id", namespaces=ns)] in {"SIMPLE", "TAP", "PHASE"}
    }
    assert properties[("TAP", "AC Tap Ratio")] == pytest.approx(1.07)
    assert properties[("PHASE", "AC Tap Ratio")] == pytest.approx(0.92)
    assert properties[("PHASE", "AC Fixed Shift Angle")] == pytest.approx(math.degrees(-0.25))
    for name in ("SIMPLE", "TAP"):
        assert properties[(name, "Resistance")] == pytest.approx(0.01)
        assert properties[(name, "Reactance")] == pytest.approx(0.05)
    assert properties[("PHASE", "Resistance")] == pytest.approx(0.04)
    assert properties[("PHASE", "Reactance")] == pytest.approx(0.2)

    reverse_script = """
import sys
from pathlib import Path
from r2x_core import DataFile, DataStore, PluginContext
from r2x_plexos import PLEXOSConfig, PLEXOSParser
from r2x_plexos_to_sienna.plugin_config import PlexosToSiennaConfig
from r2x_plexos_to_sienna.translation import plexos_to_sienna
from r2x_sienna.models import Transformer2W, TapTransformer, PhaseShiftingTransformer

folder = Path(sys.argv[1])
store = DataStore(path=folder)
store.add_data([DataFile(name="xml_file", fpath=next(folder.glob("*.xml")))])
config = PLEXOSConfig(model_name="model_2030", horizon_year=2030,
                      models=("r2x_plexos.models", "r2x_sienna.models"))
parsed = PLEXOSParser.from_context(PluginContext(config=config, store=store)).run().system
result = plexos_to_sienna(parsed, PlexosToSiennaConfig())
tap = result.get_component(TapTransformer, "TAP")
phase = result.get_component(PhaseShiftingTransformer, "PHASE")
simple = result.get_component(Transformer2W, "SIMPLE")
assert abs(tap.tap - 1.07) < 1e-12
assert abs(phase.tap - 0.92) < 1e-12
assert abs(getattr(phase, chr(0x03B1)) - (-0.25)) < 1e-12
for transformer, r, x in ((simple, 0.01, 0.05), (tap, 0.01, 0.05), (phase, 0.04, 0.2)):
    assert transformer.base_power == 100.0
    assert abs(transformer.r - r) < 1e-12
    assert abs(transformer.x - x) < 1e-12
"""
    subprocess.run([sys.executable, "-c", reverse_script, str(tmp_path)], check=True, capture_output=True)


def test_reference_buses_round_trip_across_two_islands(tmp_path):
    from r2x_plexos import PLEXOSConfig, PLEXOSExporter

    from r2x_core import PluginContext

    source = _build_source_system()
    bus1 = source.get_component(ACBus, "Bus-1")
    bus2 = source.get_component(ACBus, "Bus-2")
    bus1.bustype = ACBusTypes.REF
    other_area = Area(name="A2", category="region")
    source.add_component(other_area)
    bus2.area = other_area
    bus3 = ACBus(name="Bus-3", base_voltage=138.0, bustype=ACBusTypes.REF, number=3, area=bus1.area)
    bus4 = ACBus(name="Bus-4", base_voltage=138.0, bustype=ACBusTypes.PQ, number=4, area=bus1.area)
    source.add_component(bus3)
    source.add_component(bus4)
    arc = Arc(from_to=bus3, to_from=bus4)
    source.add_component(arc)
    source.add_component(
        Line(
            name="Line-3-4",
            rating=100.0,
            r=0.01,
            x=0.1,
            arc=arc,
            b=FromTo_ToFrom(from_to=0.0, to_from=0.0),
            active_power_flow=0.0,
            reactive_power_flow=0.0,
            angle_limits=MinMax(min=-0.03, max=0.03),
        )
    )

    target = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    for name in ("Bus-1", "Bus-3"):
        assert target.get_component(PLEXOSNode, name).is_slack_bus == -1
    for name in ("Bus-2", "Bus-4"):
        assert target.get_component(PLEXOSNode, name).is_slack_bus == 0
    fallback = target.get_component(PLEXOSNode, "Bus-2")
    assert any(
        membership.collection == CollectionEnum.ReferenceNode
        for membership in target.get_supplemental_attributes_with_component(fallback, PLEXOSMembership)
    )

    PLEXOSExporter.from_context(
        PluginContext(system=target, config=PLEXOSConfig(horizon_year=2030, output_path=str(tmp_path)))
    ).on_export().unwrap()
    reverse_script = """
import sys
from pathlib import Path
from r2x_core import DataFile, DataStore, PluginContext
from r2x_plexos import PLEXOSConfig, PLEXOSParser
from r2x_plexos_to_sienna.plugin_config import PlexosToSiennaConfig
from r2x_plexos_to_sienna.translation import plexos_to_sienna
from r2x_sienna import SiennaExporter
from r2x_sienna.models import ACBus
from r2x_sienna.models.enums import ACBusTypes
from r2x_sienna.plugin_config import SiennaExporterConfig

folder = Path(sys.argv[1])
store = DataStore(path=folder)
store.add_data([DataFile(name="xml_file", fpath=next(folder.glob("*.xml")))])
config = PLEXOSConfig(model_name="model_2030", horizon_year=2030,
                      models=("r2x_plexos.models", "r2x_sienna.models"))
parsed = PLEXOSParser.from_context(PluginContext(config=config, store=store)).run().system
result = plexos_to_sienna(parsed, PlexosToSiennaConfig())
types = {bus.name: bus.bustype for bus in result.get_components(ACBus)}
assert types == {"Bus-1": ACBusTypes.REF, "Bus-2": ACBusTypes.PQ,
                 "Bus-3": ACBusTypes.REF, "Bus-4": ACBusTypes.PQ}, types
output = folder / "roundtrip.json"
SiennaExporter.from_context(
    PluginContext(system=result, config=SiennaExporterConfig(output_path=str(output)))
).on_export().unwrap()
"""
    proc = subprocess.run(
        [sys.executable, "-c", reverse_script, str(tmp_path)], capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_sienna_to_plexos_translates_thermal_generator():
    source = _build_source_system()
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    generators = list(result.get_components(PLEXOSGenerator))
    gen_names = {g.name for g in generators}
    assert "THERM1" in gen_names


def test_sienna_to_plexos_translates_renewable_generator():
    source = _build_source_system()
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    generators = list(result.get_components(PLEXOSGenerator))
    gen_names = {g.name for g in generators}
    assert "SOLAR1" in gen_names


def test_sienna_to_plexos_translates_battery():
    source = _build_source_system()
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    batteries = list(result.get_components(PLEXOSBattery))
    assert any(b.name == "BAT1" for b in batteries)


def test_sienna_to_plexos_translates_line():
    source = _build_source_system()
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    lines = list(result.get_components(PLEXOSLine))
    assert any(ln.name == "Line-1-2" for ln in lines)


def test_sienna_to_plexos_translates_reserve():
    source = _build_source_system()
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    reserves = list(result.get_components(PLEXOSReserve))
    assert any(r.name == "SPIN1" for r in reserves)


def test_sienna_to_plexos_translates_reserve_requirement_time_series():
    source = _build_source_system()
    source.base_power = 100.0
    reserve = next(item for item in source.get_components(VariableReserve) if item.name == "SPIN1")
    source.add_time_series(
        SingleTimeSeries.from_array(
            data=[0.1, 0.2],
            name="requirement",
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2023, 1, 1),
        ),
        reserve,
    )

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    target_reserve = next(item for item in result.get_components(PLEXOSReserve) if item.name == "SPIN1")
    time_series = result.list_time_series(target_reserve, name="min_provision")

    assert len(time_series) == 1
    assert [float(value) for value in time_series[0].data] == [10.0, 20.0]
    assert [meta.name for meta in result.time_series.list_time_series_metadata(target_reserve)] == [
        "min_provision"
    ]


@pytest.mark.parametrize("base_power", [100.0, 200.0])
def test_reserve_requirement_multiplier_round_trip(base_power, tmp_path):
    import csv

    from r2x_plexos import PLEXOSConfig, PLEXOSExporter
    from r2x_sienna.exporter import set_time_series_scaling_factor_multiplier

    from r2x_core import PluginContext

    source = _build_source_system()
    source.base_power = base_power
    reserve = source.get_component(VariableReserve, "SPIN1")
    reserve.requirement = 0.25
    source.add_time_series(
        SingleTimeSeries.from_array(
            data=[0.2, 0.8] * 4380,
            name="requirement",
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2023, 1, 1),
        ),
        reserve,
    )
    set_time_series_scaling_factor_multiplier(source, reserve, "requirement", "get_requirement")

    plexos = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    target_reserve = plexos.get_component(PLEXOSReserve, "SPIN1")
    profile = plexos.get_time_series(target_reserve, name="min_provision")
    expected_mw = [0.2 * 0.25 * base_power, 0.8 * 0.25 * base_power]
    assert profile.data_array == pytest.approx(expected_mw * 4380)

    PLEXOSExporter.from_context(
        PluginContext(system=plexos, config=PLEXOSConfig(horizon_year=2023, output_path=str(tmp_path)))
    ).on_export().unwrap()
    csv_path = next(tmp_path.glob("Data/PLEXOSReserve_min_provision_*.csv"))
    with csv_path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [float(row["SPIN1"]) for row in rows] == pytest.approx(expected_mw * 4380)

    reverse_script = """
import sys
from pathlib import Path
import numpy as np
from r2x_core import DataFile, DataStore, PluginContext
from r2x_plexos import PLEXOSConfig, PLEXOSParser
from r2x_plexos_to_sienna.plugin_config import PlexosToSiennaConfig
from r2x_plexos_to_sienna.translation import plexos_to_sienna
from r2x_sienna.models import VariableReserve

folder = Path(sys.argv[1])
store = DataStore(path=folder)
store.add_data([DataFile(name="xml_file", fpath=next(folder.glob("*.xml")))])
config = PLEXOSConfig(model_name="model_2023", horizon_year=2023,
                      models=("r2x_plexos.models", "r2x_sienna.models"))
parsed = PLEXOSParser.from_context(PluginContext(config=config, store=store)).run().system
result = plexos_to_sienna(parsed, PlexosToSiennaConfig())
reserve = result.get_component(VariableReserve, "SPIN1")
profile = result.get_time_series(reserve, name="requirement")
actual = profile.data_array * reserve.requirement * result.base_power
expected = [float(sys.argv[2]), float(sys.argv[3])]
assert len(actual) >= 2
np.testing.assert_allclose(actual, np.resize(expected, len(actual)), rtol=1e-10, atol=1e-8)
"""
    proc = subprocess.run(
        [sys.executable, "-c", reverse_script, str(tmp_path), *map(str, expected_mw)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_hydro_budget_weekly_round_trip(tmp_path):
    from r2x_plexos import PLEXOSConfig, PLEXOSExporter
    from r2x_plexos.datafile_handler import extract_one_time_series
    from r2x_sienna.exporter import set_time_series_scaling_factor_multiplier

    from r2x_core import PluginContext

    source = _build_source_system()
    bus = source.get_component(ACBus, "Bus-1")
    bus.bustype = ACBusTypes.REF
    hydro = HydroDispatch.example().model_copy(
        update={
            "name": "HYDRO",
            "bus": bus,
            "category": "hyded",
            "base_power": 200.0,
            "rating": 1.0,
            "active_power": 0.0,
            "active_power_limits": MinMax(min=0.0, max=1.0),
        }
    )
    source.add_component(hydro)
    source.add_time_series(
        SingleTimeSeries.from_array(
            data=[0.25, 0.75] * 84 + [0.25] * (8760 - 168),
            name="hydro_budget",
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2023, 1, 1),
        ),
        hydro,
    )
    set_time_series_scaling_factor_multiplier(source, hydro, "hydro_budget", "get_max_active_power")

    plexos = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    target = plexos.get_component(PLEXOSGenerator, "HYDRO")
    weekly = plexos.get_time_series(target, name="hydro_budget")
    assert weekly.resolution == timedelta(weeks=1)
    assert weekly.data_array[:2] == pytest.approx([16.8, 8.4])
    PLEXOSExporter.from_context(
        PluginContext(system=plexos, config=PLEXOSConfig(horizon_year=2023, output_path=str(tmp_path)))
    ).on_export().unwrap()
    csv_path = next(tmp_path.glob("Data/PLEXOSGenerator_hydro_budget_*.csv"))
    parsed_budget = extract_one_time_series(str(csv_path), "HYDRO", year=2023)
    if (
        isinstance(parsed_budget, SingleTimeSeries)
        and parsed_budget.data_array[0] == pytest.approx(16.8)
        and parsed_budget.data_array[1] == 0.0
        and parsed_budget.data_array[168] == pytest.approx(8.4)
    ):
        pytest.xfail("r2x-plexos parser does not hold weekly DateTime values; upstream fix #126 is required")

    reverse_script = """
import json
import sys
from pathlib import Path
import numpy as np
from r2x_core import DataFile, DataStore, PluginContext
from r2x_plexos import PLEXOSConfig, PLEXOSParser
from r2x_plexos_to_sienna.plugin_config import PlexosToSiennaConfig
from r2x_plexos_to_sienna.translation import plexos_to_sienna
from r2x_sienna import SiennaExporter
from r2x_sienna.models import HydroDispatch
from r2x_sienna.plugin_config import SiennaExporterConfig

folder = Path(sys.argv[1])
store = DataStore(path=folder)
store.add_data([DataFile(name="xml_file", fpath=next(folder.glob("*.xml")))])
config = PLEXOSConfig(model_name="model_2023", horizon_year=2023,
                      models=("r2x_plexos.models", "r2x_sienna.models"))
parsed = PLEXOSParser.from_context(PluginContext(config=config, store=store)).run().system
result = plexos_to_sienna(parsed, PlexosToSiennaConfig())
hydro = result.get_component(HydroDispatch, "HYDRO")
series = result.get_time_series(hydro, name="hydro_budget")
np.testing.assert_allclose(series.data_array[:336], [0.5] * 168 + [0.25] * 168)
row = result._time_series_mgr._metadata_store._con.execute(
    "SELECT scaling_factor_multiplier FROM time_series_associations WHERE owner_uuid = ? AND name = ?",
    (str(hydro.uuid), "hydro_budget"),
).fetchone()
assert json.loads(row[0])["__metadata__"]["function"] == "get_max_active_power"
SiennaExporter.from_context(
    PluginContext(system=result, config=SiennaExporterConfig(output_path=str(folder / "hydro.json")))
).on_export().unwrap()
"""
    proc = subprocess.run(
        [sys.executable, "-c", reverse_script, str(tmp_path)], capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_reserve_requirement_rejects_unsupported_multiplier():
    from r2x_sienna.exporter import set_time_series_scaling_factor_multiplier

    source = _build_source_system()
    reserve = source.get_component(VariableReserve, "SPIN1")
    source.add_time_series(
        SingleTimeSeries.from_array(
            data=[0.2, 0.8],
            name="requirement",
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2023, 1, 1),
        ),
        reserve,
    )
    set_time_series_scaling_factor_multiplier(source, reserve, "requirement", "require_max")

    with pytest.raises(ValueError, match="require_max"):
        sienna_to_plexos(source, config=SiennaToPlexosConfig())


@pytest.mark.parametrize("requirement", [0.0, 0.25])
def test_reserve_requirement_uses_multiplier_per_association(requirement):
    from infrasys.normalization import NormalizationByValue
    from r2x_sienna.exporter import set_time_series_scaling_factor_multiplier

    source = _build_source_system()
    source.base_power = 100.0
    reserve = source.get_component(VariableReserve, "SPIN1")
    reserve.requirement = requirement
    source.add_time_series(
        SingleTimeSeries.from_array(
            data=[10.0, 20.0],
            name="requirement",
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2023, 1, 1),
            normalization=NormalizationByValue(value=20.0),
        ),
        reserve,
        scenario="scaled",
    )
    set_time_series_scaling_factor_multiplier(source, reserve, "requirement", "get_requirement")
    source.add_time_series(
        SingleTimeSeries.from_array(
            data=[0.2, 0.8],
            name="requirement",
            resolution=timedelta(hours=1),
            initial_timestamp=datetime(2023, 1, 1),
        ),
        reserve,
        scenario="unscaled",
    )

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    target_reserve = result.get_component(PLEXOSReserve, "SPIN1")
    scaled = result.get_time_series(target_reserve, name="min_provision", scenario="scaled")
    unscaled = result.get_time_series(target_reserve, name="min_provision", scenario="unscaled")
    assert scaled.data_array == pytest.approx([0.5 * requirement * 100, requirement * 100])
    assert scaled.normalization is None
    assert unscaled.data_array == pytest.approx([20.0, 80.0])


def test_sienna_to_plexos_translates_interface():
    source = _build_source_system()
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    interfaces = list(result.get_components(PLEXOSInterface))
    assert any(i.name == "IF_A1" for i in interfaces)


def _make_source_component(bus: ACBus, name: str = "SRC1", available: bool = True) -> Source:
    """Build a minimal Source component for testing."""
    return Source(
        name=name,
        available=available,
        base_power=200.0,
        active_power=0.5,
        reactive_power=0.0,
        active_power_limits=MinMax(min=0.0, max=1.0),
        R_th=0.0,
        X_th=0.1,
        internal_voltage=1.0,
        internal_angle=0.0,
        operation_cost=ImportExportCost(),
        bus=bus,
    )


@pytest.mark.parametrize(
    ("ext", "expected_name"),
    [
        ({}, "SRC1_b2b"),
        ({"unit_name": "B2B Unit"}, "B2B Unit_b2b"),
        ({"plant_name": "B2B Plant"}, "B2B Plant_b2b"),
    ],
)
def test_source_translates_to_plexos_generator(ext, expected_name):
    """A Source component should become a PLEXOSGenerator with category 'source_b2b'."""
    source = _build_source_system()
    bus2 = next(b for b in source.get_components(ACBus) if b.name == "Bus-2")
    src = _make_source_component(bus2, name="SRC1")
    src.ext = ext
    source.add_component(src)

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    generators = {g.name: g for g in result.get_components(PLEXOSGenerator)}
    assert "SRC1" not in generators
    gen = generators[expected_name]
    assert gen.category == "source_b2b"
    # max_capacity = active_power_limits.max (1.0 pu) * base_power (200 MVA) = 200 MW
    assert gen.max_capacity == 200.0
    assert gen.units == 1  # available=True


def test_generator_display_names_avoid_existing_and_assigned_names():
    from r2x_sienna_to_plexos.getters import _build_generator_display_name_index

    from r2x_core import PluginContext

    source = _build_source_system()
    bus = next(b for b in source.get_components(ACBus) if b.name == "Bus-2")
    thermal = source.get_component(ThermalStandard, "THERM1")
    thermal.ext = {"unit_name": "X_b2b"}
    for name, unit_name in (("a", "X"), ("c", "X_1"), ("d", "X_2"), ("e", "X")):
        component = _make_source_component(bus, name=name)
        component.ext = {"unit_name": unit_name}
        source.add_component(component)

    names = _build_generator_display_name_index(
        PluginContext(source_system=source, config=SiennaToPlexosConfig())
    )

    assert names["c"] == "X_1_b2b"
    assert names["d"] == "X_2_b2b"
    assert names["a"] == "X_3_b2b"
    assert names["e"] == "X_4_b2b"
    assert len(names.values()) == len(set(names.values()))


def test_unavailable_source_has_units_zero():
    """A Source with available=False should have units=0 in the PLEXOS generator."""
    source = _build_source_system()
    bus2 = next(b for b in source.get_components(ACBus) if b.name == "Bus-2")
    src = _make_source_component(bus2, name="SRC_OFF", available=False)
    source.add_component(src)

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    generators = {g.name: g for g in result.get_components(PLEXOSGenerator)}
    assert "SRC_OFF_b2b" in generators
    assert generators["SRC_OFF_b2b"].units == 0


def test_source_gets_node_membership():
    """A Source's PLEXOSGenerator should receive a node membership for its bus."""
    source = _build_source_system()
    bus2 = next(b for b in source.get_components(ACBus) if b.name == "Bus-2")
    src = _make_source_component(bus2, name="SRC1")
    source.add_component(src)
    source.add_time_series(
        SingleTimeSeries.from_array(
            [100.0, 120.0],
            name="max_active_power",
            initial_timestamp=datetime(2026, 1, 1),
            resolution=timedelta(hours=1),
        ),
        src,
    )

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    generators = {g.name: g for g in result.get_components(PLEXOSGenerator)}
    gen = generators["SRC1_b2b"]
    memberships = result.get_supplemental_attributes(PLEXOSMembership)
    assert any(m.parent_object == gen and m.child_object.name == bus2.name for m in memberships)
    series = result.list_time_series(gen, name="max_active_power")
    assert len(series) == 1
    assert list(series[0].data) == [100.0, 120.0]


@pytest.mark.parametrize("with_timeseries", [False, True])
def test_source_conflict_resolution_removes_unavailable_generator(tmp_path, with_timeseries):
    """A superseded generator cannot reappear in the serialized export."""
    from r2x_plexos import PLEXOSConfig, PLEXOSExporter

    from r2x_core import PluginContext

    source = _build_source_system()
    bus2 = next(b for b in source.get_components(ACBus) if b.name == "Bus-2")

    # Add a ThermalStandard that is unavailable, using the same name as the Source.
    conflicting_gen = ThermalStandard(
        name="CONFLICT",
        bus=bus2,
        available=False,
        active_power=0.0,
        reactive_power=0.0,
        rating=50.0,
        base_power=50.0,
        must_run=False,
        status=False,
        time_at_status=0.0,
        active_power_limits=MinMax(min=10.0, max=50.0),
        ramp_limits=None,
        time_limits=None,
        prime_mover_type=PrimeMoversType.CC,
        fuel=ThermalFuels.NATURAL_GAS,
        operation_cost=ThermalGenerationCost(
            variable=FuelCurve(
                value_curve=InputOutputCurve(
                    function_data=LinearFunctionData(proportional_term=9.5, constant_term=0.0),
                ),
                fuel_cost=2.5,
                power_units=UnitSystem.NATURAL_UNITS,
            ),
        ),
    )
    source.add_component(conflicting_gen)

    # Add a Source with the same name.
    src = _make_source_component(bus2, name="CONFLICT")
    source.add_component(src)
    if with_timeseries:
        source.add_time_series(
            SingleTimeSeries.from_array(
                [100.0, 120.0],
                name="max_active_power",
                initial_timestamp=datetime(2026, 1, 1),
                resolution=timedelta(hours=1),
            ),
            src,
        )

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    # Only the renamed Source should remain; the unavailable thermal is superseded.
    conflict_gens = [
        g for g in result.get_components(PLEXOSGenerator) if g.name in {"CONFLICT", "CONFLICT_b2b"}
    ]
    assert len(conflict_gens) == 1
    assert conflict_gens[0].name == "CONFLICT_b2b"
    assert conflict_gens[0].category == "source_b2b"
    assert conflict_gens[0].uuid == src.uuid
    if with_timeseries:
        assert list(result.list_time_series(conflict_gens[0], name="max_active_power")[0].data) == [
            100.0,
            120.0,
        ]
    stale_memberships = [
        membership
        for membership in result.get_supplemental_attributes(PLEXOSMembership)
        if any(
            isinstance(endpoint, PLEXOSGenerator) and endpoint.uuid == conflicting_gen.uuid
            for endpoint in (membership.parent_object, membership.child_object)
        )
    ]
    assert stale_memberships == []
    result.to_json(tmp_path / "translated.json")
    result = System.from_json(tmp_path / "translated.json")
    assert len([g for g in result.get_components(PLEXOSGenerator) if g.name == "CONFLICT_b2b"]) == 1
    restored = result.get_component(PLEXOSGenerator, "CONFLICT_b2b")
    assert restored.uuid == src.uuid
    if with_timeseries:
        assert list(result.list_time_series(restored, name="max_active_power")[0].data) == [100.0, 120.0]
    assert any(
        m.parent_object.uuid == restored.uuid and m.child_object.name == bus2.name
        for m in result.get_supplemental_attributes(PLEXOSMembership)
    )
    exporter = PLEXOSExporter.from_context(
        PluginContext(system=result, config=PLEXOSConfig(horizon_year=2030, output_path=str(tmp_path)))
    )
    exporter.on_export().unwrap()
    rows = exporter.db._db.fetchall(
        """
        SELECT p.name, d.value FROM t_data d
        JOIN t_property p ON p.property_id = d.property_id
        JOIN t_membership m ON m.membership_id = d.membership_id
        JOIN t_object o ON o.object_id = m.child_object_id
        WHERE o.name = ? AND m.parent_class_id = 1
        """,
        ("CONFLICT_b2b",),
    )
    for property_name, expected in (
        ("Units", 1.0),
        ("Max Capacity", 200.0),
        ("Rating", 0.0 if with_timeseries else 200.0),
    ):
        values = [float(value) for name, value in rows if name == property_name]
        assert values == [expected]


def test_unavailable_generator_without_matching_source_remains_in_translation():
    source = _build_source_system()
    source.get_component(ThermalStandard, "THERM1").available = False

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    assert result.get_component(PLEXOSGenerator, "THERM1").units == 0


def _make_ie_cost(
    import_power: list[float],
    import_price: list[float],
    export_power: list[float],
    export_price: list[float],
) -> ImportExportCost:
    """Build an ImportExportCost with piecewise step offer curves."""
    from infrasys.cost_curves import CostCurve

    import_curve = CostCurve(
        value_curve=IncrementalCurve(
            function_data=PiecewiseStepData(x_coords=import_power, y_coords=import_price),
            initial_input=0.0,
            input_at_zero=0.0,
        ),
        power_units=UnitSystem.NATURAL_UNITS,
    )
    export_curve = CostCurve(
        value_curve=IncrementalCurve(
            function_data=PiecewiseStepData(x_coords=export_power, y_coords=export_price),
            initial_input=0.0,
            input_at_zero=0.0,
        ),
        power_units=UnitSystem.NATURAL_UNITS,
    )
    return ImportExportCost(import_offer_curves=import_curve, export_offer_curves=export_curve)


def test_source_offer_curves_populate_plexos_fields():
    """Import/export offer curves on Source should be translated to offer_price/quantity and pump_bid fields."""
    source = _build_source_system()
    bus2 = next(b for b in source.get_components(ACBus) if b.name == "Bus-2")

    ie_cost = _make_ie_cost(
        import_power=[0.0, 100.0, 105.0, 120.0, 200.0],
        import_price=[5.0, 10.0, 20.0, 40.0],
        export_power=[0.0, 100.0, 105.0, 120.0, 200.0],
        export_price=[40.0, 20.0, 10.0, 5.0],
    )
    src = Source(
        name="SRC_CURVE",
        available=True,
        base_power=0.0,  # capacity comes from the curve
        active_power=0.0,
        reactive_power=0.0,
        active_power_limits=MinMax(min=0.0, max=0.0),
        R_th=0.0,
        X_th=0.1,
        internal_voltage=1.0,
        internal_angle=0.0,
        operation_cost=ie_cost,
        bus=bus2,
    )
    source.add_component(src)

    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())

    generators = {g.name: g for g in result.get_components(PLEXOSGenerator)}
    assert "SRC_CURVE_b2b" in generators
    gen = generators["SRC_CURVE_b2b"]

    # max_capacity falls back to import curve extent (200 MW)
    assert gen.max_capacity == 200.0

    # offer bands from import_offer_curves
    assert gen.offer_price == {1: 5.0, 2: 10.0, 3: 20.0, 4: 40.0}
    assert gen.offer_quantity == {1: 100.0, 2: 5.0, 3: 15.0, 4: 80.0}

    # pump bid bands from export_offer_curves
    assert gen.pump_bid_price == {1: 40.0, 2: 20.0, 3: 10.0, 4: 5.0}
    assert gen.pump_bid_quantity == {1: 100.0, 2: 5.0, 3: 15.0, 4: 80.0}


def test_source_equal_offer_bands_survive_translation_and_serialization(tmp_path):
    source = _build_source_system()
    bus = next(b for b in source.get_components(ACBus) if b.name == "Bus-2")
    src = _make_source_component(bus, name="SRC_CURVE")
    src.operation_cost = _make_ie_cost(
        import_power=[0.0, 50.0, 100.0, 250.0],
        import_price=[41.918, 45.384, 45.384],
        export_power=[0.0, 50.0, 100.0, 250.0],
        export_price=[45.93, 42.4475, 42.4475],
    )
    source.add_component(src)
    result = sienna_to_plexos(source, config=SiennaToPlexosConfig())
    expected_bands = {
        "offer_quantity": {1: 50.0, 2: 50.0, 3: 150.0},
        "offer_price": {1: 41.918, 2: 45.384, 3: 45.384},
        "pump_bid_quantity": {1: 50.0, 2: 50.0, 3: 150.0},
        "pump_bid_price": {1: 45.93, 2: 42.4475, 3: 42.4475},
    }
    translated = result.get_component(PLEXOSGenerator, "SRC_CURVE_b2b")
    for field, expected in expected_bands.items():
        assert getattr(translated, field) == expected

    result.to_json(tmp_path / "translated.json")
    result = System.from_json(tmp_path / "translated.json")
    restored = result.get_component(PLEXOSGenerator, "SRC_CURVE_b2b")
    for field, expected in expected_bands.items():
        assert getattr(restored, field) == expected


def test_generator_description_is_exported_to_t_object(tmp_path):
    from r2x_plexos import PLEXOSConfig, PLEXOSExporter

    from r2x_core import PluginContext

    result = sienna_to_plexos(_build_source_system(), config=SiennaToPlexosConfig())
    thermal = result.get_component(PLEXOSGenerator, "THERM1")
    assert thermal.description == "prime_mover: CC, fuel_type: NATURAL_GAS"
    assert thermal.ext == {"sienna_type": "ThermalStandard"}

    config = PLEXOSConfig(horizon_year=2030, output_path=str(tmp_path))
    exporter = PLEXOSExporter.from_context(PluginContext(system=result, config=config))
    exporter.on_export().unwrap()

    rows = exporter.db._db.fetchall("SELECT description FROM t_object WHERE name = ?", ("THERM1",))
    assert rows == [("prime_mover: CC, fuel_type: NATURAL_GAS",)]


def test_region_description_is_exported_to_t_object(tmp_path, monkeypatch):
    from r2x_plexos import PLEXOSConfig, PLEXOSExporter
    from r2x_plexos.models import PLEXOSRegion
    from r2x_sienna_to_plexos import getters

    from r2x_core import PluginContext

    monkeypatch.setattr(getters, "_resolve_iso_rto_description_for_buses", lambda buses, ctx: "ercot")
    result = sienna_to_plexos(_build_source_system(), config=SiennaToPlexosConfig())
    region = result.get_component(PLEXOSRegion, "A1")
    assert region.description == "ISO/RTOs where region belongs to: ercot"

    config = PLEXOSConfig(horizon_year=2030, output_path=str(tmp_path))
    exporter = PLEXOSExporter.from_context(PluginContext(system=result, config=config))
    exporter.on_export().unwrap()

    rows = exporter.db._db.fetchall("SELECT description FROM t_object WHERE name = ?", ("A1",))
    assert ("ISO/RTOs where region belongs to: ercot",) in rows
