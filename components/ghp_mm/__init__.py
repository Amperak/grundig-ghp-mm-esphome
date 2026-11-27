"""ESPHome komponenta: odposlech + omezeny zapis na sbernici RS485 mezi
tepelnym cerpadlem Grundig GHP-MMxx (master) a ovladacem GR-LC07 (slave 240).

Protokol prevzat z popisu v https://github.com/a1bert01/GHP-MM-sniffer
(kod je napsany znovu, ne zkopirovany).
"""

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome import pins
from esphome.components import uart
from esphome.const import CONF_ID

DEPENDENCIES = ["uart"]

CONF_FLOW_CONTROL_PIN = "flow_control_pin"
CONF_SLAVE_ID = "slave_id"
CONF_LOG_FRAMES = "log_frames"
CONF_LOG_REG_CHANGES = "log_reg_changes"

ghp_mm_ns = cg.esphome_ns.namespace("ghp_mm")
GhpMm = ghp_mm_ns.class_("GhpMm", cg.Component, uart.UARTDevice)

CONFIG_SCHEMA = (
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(GhpMm),
            cv.Optional(CONF_FLOW_CONTROL_PIN): pins.gpio_output_pin_schema,
            cv.Optional(CONF_SLAVE_ID, default=240): cv.int_range(min=1, max=255),
            cv.Optional(CONF_LOG_FRAMES, default=False): cv.boolean,
            cv.Optional(CONF_LOG_REG_CHANGES, default=False): cv.boolean,
        }
    )
    .extend(cv.COMPONENT_SCHEMA)
    .extend(uart.UART_DEVICE_SCHEMA)
)

FINAL_VALIDATE_SCHEMA = uart.final_validate_device_schema(
    "ghp_mm", baud_rate=9600, require_rx=True
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    await uart.register_uart_device(var, config)
    cg.add(var.set_slave_id(config[CONF_SLAVE_ID]))
    cg.add(var.set_log_frames(config[CONF_LOG_FRAMES]))
    cg.add(var.set_log_reg_changes(config[CONF_LOG_REG_CHANGES]))
    if CONF_FLOW_CONTROL_PIN in config:
        pin = await cg.gpio_pin_expression(config[CONF_FLOW_CONTROL_PIN])
        cg.add(var.set_flow_control_pin(pin))
