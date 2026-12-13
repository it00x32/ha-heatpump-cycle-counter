"""Config flow and options flow for Heat Pump Cycle Counter."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_DELTA_FALL,
    CONF_DELTA_RISE,
    CONF_DETECTION_MODE,
    CONF_DHW_ENABLED,
    CONF_DHW_TEMP_THRESHOLD,
    CONF_FLOW_TEMP_ENTITY,
    CONF_MIN_PAUSE_MINUTES,
    CONF_NAME,
    CONF_POWER_ENTITY,
    CONF_POWER_MODE,
    CONF_POWER_OFF_W,
    CONF_POWER_ON_W,
    CONF_SETPOINT_ENTITY,
    CONF_SETPOINT_OFFSET_OFF,
    CONF_SETPOINT_OFFSET_ON,
    CONF_TEMP_OFF,
    CONF_TEMP_ON,
    DEFAULT_DELTA_FALL,
    DEFAULT_DELTA_RISE,
    DEFAULT_DETECTION_MODE,
    DEFAULT_DHW_ENABLED,
    DEFAULT_DHW_TEMP_THRESHOLD,
    DEFAULT_MIN_PAUSE_MINUTES,
    DEFAULT_NAME,
    DEFAULT_POWER_MODE,
    DEFAULT_POWER_OFF_W,
    DEFAULT_POWER_ON_W,
    DEFAULT_SETPOINT_OFFSET_OFF,
    DEFAULT_SETPOINT_OFFSET_ON,
    DEFAULT_TEMP_OFF,
    DEFAULT_TEMP_ON,
    DETECTION_MODE_DELTA,
    DETECTION_MODE_HYSTERESIS,
    DETECTION_MODE_SETPOINT,
    DETECTION_MODES,
    DOMAIN,
    POWER_MODE_DEDICATED,
    POWER_MODE_HOUSE_TOTAL,
    POWER_MODE_NONE,
    POWER_MODES,
)


def _build_base_schema(defaults: dict[str, Any], include_name: bool = True) -> vol.Schema:
    """Build step-1 schema (sensors and modes)."""
    fields: dict[Any, Any] = {}
    if include_name:
        fields[vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME))] = (
            TextSelector()
        )

    flow_default = defaults.get(CONF_FLOW_TEMP_ENTITY)
    fields[
        vol.Optional(
            CONF_FLOW_TEMP_ENTITY,
            description={"suggested_value": flow_default} if flow_default else None,
        )
    ] = EntitySelector(EntitySelectorConfig(domain="sensor", device_class="temperature"))

    fields[
        vol.Required(
            CONF_DETECTION_MODE,
            default=defaults.get(CONF_DETECTION_MODE, DEFAULT_DETECTION_MODE),
        )
    ] = SelectSelector(
        SelectSelectorConfig(
            options=DETECTION_MODES,
            mode=SelectSelectorMode.DROPDOWN,
            translation_key="detection_mode",
        )
    )

    power_default = defaults.get(CONF_POWER_ENTITY)
    fields[
        vol.Optional(
            CONF_POWER_ENTITY,
            description={"suggested_value": power_default} if power_default else None,
        )
    ] = EntitySelector(EntitySelectorConfig(domain="sensor", device_class="power"))

    fields[
        vol.Required(
            CONF_POWER_MODE,
            default=defaults.get(CONF_POWER_MODE, DEFAULT_POWER_MODE),
        )
    ] = SelectSelector(
        SelectSelectorConfig(
            options=POWER_MODES,
            mode=SelectSelectorMode.DROPDOWN,
            translation_key="power_mode",
        )
    )
    return vol.Schema(fields)


def _build_thresholds_schema(base: dict[str, Any], defaults: dict[str, Any]) -> vol.Schema:
    """Build step-2 schema tailored to the chosen detection & power modes."""
    fields: dict[Any, Any] = {}
    det_mode = base.get(CONF_DETECTION_MODE, DEFAULT_DETECTION_MODE)
    power_mode = base.get(CONF_POWER_MODE, DEFAULT_POWER_MODE)
    has_power = bool(base.get(CONF_POWER_ENTITY)) and power_mode != POWER_MODE_NONE

    if power_mode != POWER_MODE_DEDICATED:
        if det_mode == DETECTION_MODE_HYSTERESIS:
            fields[
                vol.Required(
                    CONF_TEMP_ON,
                    default=defaults.get(CONF_TEMP_ON, DEFAULT_TEMP_ON),
                )
            ] = NumberSelector(
                NumberSelectorConfig(
                    min=10.0, max=80.0, step=0.5, unit_of_measurement="°C", mode=NumberSelectorMode.BOX
                )
            )
            fields[
                vol.Required(
                    CONF_TEMP_OFF,
                    default=defaults.get(CONF_TEMP_OFF, DEFAULT_TEMP_OFF),
                )
            ] = NumberSelector(
                NumberSelectorConfig(
                    min=10.0, max=80.0, step=0.5, unit_of_measurement="°C", mode=NumberSelectorMode.BOX
                )
            )
        elif det_mode == DETECTION_MODE_DELTA:
            fields[
                vol.Required(
                    CONF_DELTA_RISE,
                    default=defaults.get(CONF_DELTA_RISE, DEFAULT_DELTA_RISE),
                )
            ] = NumberSelector(
                NumberSelectorConfig(
                    min=0.5, max=20.0, step=0.5, unit_of_measurement="°C", mode=NumberSelectorMode.BOX
                )
            )
            fields[
                vol.Required(
                    CONF_DELTA_FALL,
                    default=defaults.get(CONF_DELTA_FALL, DEFAULT_DELTA_FALL),
                )
            ] = NumberSelector(
                NumberSelectorConfig(
                    min=0.5, max=20.0, step=0.5, unit_of_measurement="°C", mode=NumberSelectorMode.BOX
                )
            )
        elif det_mode == DETECTION_MODE_SETPOINT:
            sp_default = defaults.get(CONF_SETPOINT_ENTITY)
            fields[
                vol.Required(
                    CONF_SETPOINT_ENTITY,
                    description={"suggested_value": sp_default} if sp_default else None,
                )
            ] = EntitySelector(
                EntitySelectorConfig(domain="sensor", device_class="temperature")
            )
            fields[
                vol.Required(
                    CONF_SETPOINT_OFFSET_ON,
                    default=defaults.get(
                        CONF_SETPOINT_OFFSET_ON, DEFAULT_SETPOINT_OFFSET_ON
                    ),
                )
            ] = NumberSelector(
                NumberSelectorConfig(
                    min=-5.0, max=10.0, step=0.5, unit_of_measurement="°C", mode=NumberSelectorMode.BOX
                )
            )
            fields[
                vol.Required(
                    CONF_SETPOINT_OFFSET_OFF,
                    default=defaults.get(
                        CONF_SETPOINT_OFFSET_OFF, DEFAULT_SETPOINT_OFFSET_OFF
                    ),
                )
            ] = NumberSelector(
                NumberSelectorConfig(
                    min=-5.0, max=10.0, step=0.5, unit_of_measurement="°C", mode=NumberSelectorMode.BOX
                )
            )

    if has_power:
        default_on = (
            400.0 if power_mode == POWER_MODE_DEDICATED else DEFAULT_POWER_ON_W
        )
        default_off = (
            150.0 if power_mode == POWER_MODE_DEDICATED else DEFAULT_POWER_OFF_W
        )
        fields[
            vol.Required(
                CONF_POWER_ON_W,
                default=defaults.get(CONF_POWER_ON_W, default_on),
            )
        ] = NumberSelector(
            NumberSelectorConfig(
                min=50.0, max=15000.0, step=50.0, unit_of_measurement="W", mode=NumberSelectorMode.BOX
            )
        )
        fields[
            vol.Required(
                CONF_POWER_OFF_W,
                default=defaults.get(CONF_POWER_OFF_W, default_off),
            )
        ] = NumberSelector(
            NumberSelectorConfig(
                min=0.0, max=15000.0, step=50.0, unit_of_measurement="W", mode=NumberSelectorMode.BOX
            )
        )

    fields[
        vol.Required(
            CONF_DHW_ENABLED,
            default=defaults.get(CONF_DHW_ENABLED, DEFAULT_DHW_ENABLED),
        )
    ] = BooleanSelector()

    fields[
        vol.Required(
            CONF_DHW_TEMP_THRESHOLD,
            default=defaults.get(CONF_DHW_TEMP_THRESHOLD, DEFAULT_DHW_TEMP_THRESHOLD),
        )
    ] = NumberSelector(
        NumberSelectorConfig(
            min=30.0, max=80.0, step=1.0, unit_of_measurement="°C", mode=NumberSelectorMode.BOX
        )
    )

    fields[
        vol.Required(
            CONF_MIN_PAUSE_MINUTES,
            default=defaults.get(CONF_MIN_PAUSE_MINUTES, DEFAULT_MIN_PAUSE_MINUTES),
        )
    ] = NumberSelector(
        NumberSelectorConfig(
            min=0, max=60, step=1, unit_of_measurement="min", mode=NumberSelectorMode.BOX
        )
    )

    return vol.Schema(fields)


def _validate_base_input(user_input: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    flow_entity = user_input.get(CONF_FLOW_TEMP_ENTITY)
    power_entity = user_input.get(CONF_POWER_ENTITY)
    power_mode = user_input.get(CONF_POWER_MODE, POWER_MODE_NONE)

    if power_mode != POWER_MODE_NONE and not power_entity:
        errors[CONF_POWER_ENTITY] = "power_entity_required"
    if power_mode != POWER_MODE_DEDICATED and not flow_entity:
        errors[CONF_FLOW_TEMP_ENTITY] = "flow_temp_required"
    if not flow_entity and not power_entity:
        errors["base"] = "sensor_required"
    return errors


class HeatPumpCycleConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Heat Pump Cycle Counter."""

    VERSION = 1

    def __init__(self) -> None:
        self._base_data: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_base_input(user_input)
            if not errors:
                self._base_data = dict(user_input)
                if not self._base_data.get(CONF_POWER_ENTITY):
                    self._base_data[CONF_POWER_MODE] = POWER_MODE_NONE
                return await self.async_step_thresholds()

        return self.async_show_form(
            step_id="user",
            data_schema=_build_base_schema(user_input or {}, include_name=True),
            errors=errors,
        )

    async def async_step_thresholds(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if (
                CONF_TEMP_ON in user_input
                and CONF_TEMP_OFF in user_input
                and user_input[CONF_TEMP_ON] <= user_input[CONF_TEMP_OFF]
            ):
                errors[CONF_TEMP_ON] = "temp_on_must_exceed_off"
            if (
                CONF_POWER_ON_W in user_input
                and CONF_POWER_OFF_W in user_input
                and user_input[CONF_POWER_ON_W] <= user_input[CONF_POWER_OFF_W]
            ):
                errors[CONF_POWER_ON_W] = "power_on_must_exceed_off"

            if not errors:
                data = {**self._base_data, **user_input}
                return self.async_create_entry(
                    title=data.get(CONF_NAME, DEFAULT_NAME),
                    data=data,
                )

        return self.async_show_form(
            step_id="thresholds",
            data_schema=_build_thresholds_schema(self._base_data, user_input or {}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return HeatPumpCycleOptionsFlow()


class HeatPumpCycleOptionsFlow(OptionsFlow):
    """Handle options flow for Heat Pump Cycle Counter."""

    def __init__(self) -> None:
        self._base_data: dict[str, Any] = {}

    def _current_config(self) -> dict[str, Any]:
        return {**self.config_entry.data, **self.config_entry.options}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = self._current_config()

        if user_input is not None:
            errors = _validate_base_input(user_input)
            if not errors:
                self._base_data = {
                    CONF_NAME: current.get(CONF_NAME, self.config_entry.title),
                    **user_input,
                }
                if not self._base_data.get(CONF_POWER_ENTITY):
                    self._base_data[CONF_POWER_MODE] = POWER_MODE_NONE
                return await self.async_step_thresholds()

        return self.async_show_form(
            step_id="init",
            data_schema=_build_base_schema(user_input or current, include_name=False),
            errors=errors,
        )

    async def async_step_thresholds(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        current = self._current_config()

        if user_input is not None:
            if (
                CONF_TEMP_ON in user_input
                and CONF_TEMP_OFF in user_input
                and user_input[CONF_TEMP_ON] <= user_input[CONF_TEMP_OFF]
            ):
                errors[CONF_TEMP_ON] = "temp_on_must_exceed_off"
            if (
                CONF_POWER_ON_W in user_input
                and CONF_POWER_OFF_W in user_input
                and user_input[CONF_POWER_ON_W] <= user_input[CONF_POWER_OFF_W]
            ):
                errors[CONF_POWER_ON_W] = "power_on_must_exceed_off"

            if not errors:
                merged = {**self._base_data, **user_input}
                return self.async_create_entry(title="", data=merged)

        return self.async_show_form(
            step_id="thresholds",
            data_schema=_build_thresholds_schema(
                self._base_data, user_input or current
            ),
            errors=errors,
        )
