"""Configuration for Sienna-to-PLEXOS translation."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from r2x_core import PluginConfig


class SiennaToPlexosConfig(PluginConfig):
    models: tuple[str, ...] = Field(
        default=("r2x_sienna.models", "r2x_plexos.models"),
        description="Modules used to resolve Sienna sources and PLEXOS targets.",
    )
    prime_mover_mapping: Annotated[
        dict[str, list[str]] | None,
        Field(
            default_factory=dict,
            description="Prime mover/fuel to technology category mappings",
        ),
    ]
    hydro_budget_ts: Literal["hourly", "daily", "weekly", "monthly"] = Field(
        default="weekly",
        description="Output resolution for hydro budget time series.",
    )
    plexos_mva_base: float = Field(
        default=100.0,
        gt=0,
        allow_inf_nan=False,
        description="PLEXOS transmission MVA base used for three-winding transformer impedances.",
    )
