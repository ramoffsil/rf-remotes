"""RFM69 (HCW) transmitter in continuous mode, OOK or FSK, for raw RF codes."""
import esphome.codegen as cg
import esphome.config_validation as cv
from esphome import pins
from esphome.components import spi
from esphome.const import CONF_ID

CODEOWNERS = ["@ramoffsil"]
DEPENDENCIES = ["spi"]

rfm69_ook_ns = cg.esphome_ns.namespace("rfm69_ook")
RFM69OOK = rfm69_ook_ns.class_("RFM69OOK", cg.Component, spi.SPIDevice)

CONF_RESET_PIN = "reset_pin"
CONF_DATA_PIN = "data_pin"
CONF_FREQUENCY_HZ = "frequency_hz"
CONF_BITRATE = "bitrate"
CONF_OOK_THRESHOLD = "ook_threshold"
CONF_MODULATION = "modulation"
CONF_FDEV_HZ = "fdev_hz"
CONF_FEI_DEBUG = "fei_debug"

CONFIG_SCHEMA = cv.Schema({
    cv.GenerateID(): cv.declare_id(RFM69OOK),
    cv.Required(CONF_FREQUENCY_HZ): cv.int_range(min=290000000, max=1020000000),
    cv.Optional(CONF_BITRATE, default=5000): cv.int_range(min=500, max=300000),
    cv.Optional(CONF_RESET_PIN): pins.gpio_output_pin_schema,
    cv.Required(CONF_DATA_PIN): pins.internal_gpio_output_pin_schema,
    cv.Optional(CONF_OOK_THRESHOLD, default=85): cv.int_range(min=0, max=255),
    cv.Optional(CONF_MODULATION, default="ook"): cv.one_of("ook", "fsk", lower=True),
    cv.Optional(CONF_FDEV_HZ, default=30000): cv.int_range(min=600, max=300000),
    cv.Optional(CONF_FEI_DEBUG, default=False): cv.boolean,
}).extend(cv.COMPONENT_SCHEMA).extend(spi.spi_device_schema(cs_pin_required=True))


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    await spi.register_spi_device(var, config)
    cg.add(var.set_frequency(config[CONF_FREQUENCY_HZ]))
    cg.add(var.set_bitrate(config[CONF_BITRATE]))
    cg.add(var.set_ook_threshold(config[CONF_OOK_THRESHOLD]))
    cg.add(var.set_fsk(config[CONF_MODULATION] == "fsk"))
    cg.add(var.set_fdev(config[CONF_FDEV_HZ]))
    cg.add(var.set_fei_debug(config[CONF_FEI_DEBUG]))
    data_pin = await cg.gpio_pin_expression(config[CONF_DATA_PIN])
    cg.add(var.set_data_pin(data_pin))
    if CONF_RESET_PIN in config:
        reset_pin = await cg.gpio_pin_expression(config[CONF_RESET_PIN])
        cg.add(var.set_reset_pin(reset_pin))
