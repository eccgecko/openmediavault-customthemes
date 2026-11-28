#!/bin/sh
set -e

. /usr/share/openmediavault/scripts/helper-functions

SERVICE_XPATH="/config/system/customthemes"

# Fresh installs of 8.3.0 to 8.3.2 stored the default/ folder that 8.3.0 removed.
if [ "$(omv_config_get "${SERVICE_XPATH}/imagefolder")" = "/usr/share/openmediavault/customthemes/default/" ]; then
    omv_config_update "${SERVICE_XPATH}/imagefolder" "/usr/share/openmediavault/customthemes/"
fi

exit 0
