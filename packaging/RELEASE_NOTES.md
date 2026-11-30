# SwitchMap

## Что изменилось

- Для Qtech QSW добавлены метрики загрузки CPU и памяти, а также температуры через QTECH-MIB.
- SwitchMap объединяет записи из двух таблиц ARP. На коммутаторах доступа IPv4-адреса устройств определяются по MAC из ARP опрашиваемого шлюза VLAN.
- Добавлены регрессионные проверки для Qtech и для шлюза, который возвращает записи в обеих таблицах ARP.

Установщики для Windows (.exe) и Linux (.deb, .rpm), контрольные суммы и архивы исходного кода доступны в разделе Assets. Для обновления установите новую версию поверх текущей.

## Changes

- Added CPU, memory usage, and temperature monitoring for Qtech QSW switches via QTECH-MIB.
- SwitchMap combines both ARP tables and uses the polled VLAN gateway's ARP data to resolve IPv4 addresses on access switches by MAC.
- Added regression coverage for Qtech metrics and gateways that populate both ARP tables.

Windows (.exe) and Linux (.deb, .rpm) installers, checksums, and source archives are available under Assets. Install the new version over the existing installation to upgrade.
