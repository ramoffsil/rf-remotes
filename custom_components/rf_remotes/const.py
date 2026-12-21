"""Constants for RF Remotes."""
DOMAIN = "rf_remotes"

CONF_PROTOCOL = "protocol"
CONF_REMOTE_CODE = "remote_code"
CONF_TRANSMITTER = "transmitter"
CONF_CHANNELS = "channels"
CONF_REPEATS = "repeats"

PROTOCOL_LORATAP = "loratap"

# ESPHome action declared on the node (see README): esphome.<node>_rf_send
ACTION_SUFFIX = "rf_send"
ACTION_FIELD = "pulses"
