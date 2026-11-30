"""Общая таблица ARP: IP устройства на коммутаторе доступа берётся из ARP шлюза (или любого опрашиваемого коммутатора).
Без сети: ответы SNMP подставляются. argv: <рабочая папка с тестовой базой>"""
import os, sqlite3, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # папка проекта
sys.stdout.reconfigure(encoding='utf-8')
os.chdir(sys.argv[1]); sys.path[:0] = [ROOT]

fails = []
def check(name, cond, info=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  -> {info}" if info != "" else ""))
    if not cond:
        fails.append(name)

import app as m

DEV = (0x02, 0xaa, 0xbb, 0xcc, 0xdd, 0x01)     # устройство на порту 3 коммутатора доступа
DEV_MAC = "02:aa:bb:cc:dd:01"
def sfx(mac): return ".".join(map(str, mac))

def switch(fdb):
    data = {}
    for idx in (1, 2, 3):
        data[f"1.3.6.1.2.1.2.2.1.8.{idx}"] = 1
        data[f"1.3.6.1.2.1.2.2.1.2.{idx}"] = f"Ethernet1/0/{idx}"
        data[f"1.3.6.1.2.1.2.2.1.3.{idx}"] = 6
        data[f"1.3.6.1.2.1.17.1.4.1.2.{idx}"] = idx
    for mac, bp in fdb:
        data[f"1.3.6.1.2.1.17.4.3.1.1.{sfx(mac)}"] = bytes(mac)
        data[f"1.3.6.1.2.1.17.4.3.1.2.{sfx(mac)}"] = bp
    return data

ACCESS = switch([((2, 0, 0, 0, 0, 9), 1)])                     # QTech доступа: свой ARP пустой
ACCESS[f"1.3.6.1.2.1.17.7.1.2.2.1.2.10.{sfx(DEV)}"] = 3
GATEWAY = switch([(DEV, 1)])                    # шлюз видит устройство через uplink
# Старый ARP содержит запись другого VLAN, нужный MAC есть только в ipNetToPhysical.
GATEWAY[f"{m.ARP_MEDIA_TABLE}.101.10.0.6.1"] = b"\x02\xaa\xbb\xcc\xdd\x02"
GATEWAY[f"{m.ARP_PHYS_TABLE}.100.1.4.10.0.5.77"] = bytes(DEV)
GATEWAY[f"{m.ARP_PHYS_TABLE}.100.2.16.{'.'.join(['254', '128'] + ['0'] * 14)}"] = bytes(DEV)  # IPv6 — пропускается
GATEWAY[f"{m.ARP_PHYS_TABLE}.100.1.4.10.0.5.255"] = b"\xff" * 6                               # широковещательный
VIEWS = {"10.9.0.2": ACCESS, "10.9.0.1": GATEWAY}

def fake_walk_ex(ip, auth, oid, timeout=3):
    prefix = oid + "."
    return [(k, v) for k, v in sorted(VIEWS.get(ip, {}).items()) if k.startswith(prefix)], None
m.snmp_walk_ex = fake_walk_ex
m.resolve_hostnames = lambda ips, budget_sec=5: {a: "pc-buh-01" for a in ips if a == "10.0.5.77"}

check("разбор ARP: IPv4, без широковещательных и IPv6",
      m.parse_arp([(oid, value) for oid, value in GATEWAY.items() if oid.startswith(m.ARP_PHYS_TABLE + ".")])
      == {DEV_MAC: "10.0.5.77"})

m.prepare_database()
with sqlite3.connect(m.DB) as conn:
    conn.execute("DELETE FROM switches")
    ins = """INSERT INTO switches (id, name, ports, ip_address, snmp_community, switch_layout, patch_panels,
             connections, port_types, trunk_ports) VALUES (?, ?, 3, ?, 'public', 'single', '[]', '{}', '{}', '{}')"""
    conn.execute(ins, (1, "QTech доступа", "10.9.0.2"))
    conn.execute(ins, (2, "Ядро L3", "10.9.0.1"))
    conn.commit()

def dev_on_port3(result):
    return next((d for info in result.values() if isinstance(info, dict) and info.get("port") == 3
                 for d in info["devices"]), {})

r = m.poll_switch_and_log_events(1)
check("до опроса шлюза IP неизвестен", dev_on_port3(r).get("mac") == DEV_MAC and not dev_on_port3(r).get("ip"), dev_on_port3(r))

m.poll_switch_and_log_events(2)
with sqlite3.connect(m.DB) as conn:
    arp = set(conn.execute("SELECT mac, ip, switch_id FROM arp_table"))
check("ARP шлюза из обеих таблиц сохранён", arp == {(DEV_MAC, "10.0.5.77", 2), ("02:aa:bb:cc:dd:02", "10.0.6.1", 2)}, arp)

hits = m.search_network("10.0.5.77")
check("поиск по IP сразу находит устройство на коммутаторе доступа",
      any(h["switch_id"] == 1 and h["port"] == 3 for h in hits), hits)

r = m.poll_switch_and_log_events(1)
d = dev_on_port3(r)
check("следующий опрос: IP и имя подставлены из общей таблицы", d.get("ip") == "10.0.5.77" and d.get("hostname") == "pc-buh-01", d)

check("IP сохранён для таблицы портов", m.load_port_snapshot(1)["3"]["device_ips"] == ["10.0.5.77"])

# Свой ARP коммутатора важнее общего
ACCESS[f"1.3.6.1.2.1.4.22.1.2.5.10.0.5.99"] = bytes(DEV)
r = m.poll_switch_and_log_events(1)
check("собственный ARP коммутатора приоритетнее", dev_on_port3(r).get("ip") == "10.0.5.99", dev_on_port3(r))

# Старые записи забываются
with sqlite3.connect(m.DB) as conn:
    conn.execute("UPDATE arp_table SET last_seen='2000-01-01 00:00:00'")
    conn.commit()
del ACCESS[f"1.3.6.1.2.1.4.22.1.2.5.10.0.5.99"]
m.poll_switch_and_log_events(1)
with sqlite3.connect(m.DB) as conn:
    left = conn.execute("SELECT COUNT(*) FROM arp_table").fetchone()[0]
check(f"запись старше {m.ARP_KEEP_DAYS} дней удаляется", left == 0, left)

# No gateway or FDB entry: the Qtech ACK row supplies MAC, address and port.
ACCESS.clear()
ACCESS.update(switch([]))
ack = "1.3.6.1.4.1.27514.100.13.3.20.1"
ACCESS[ack + ".2.192.0.2.19"] = b"02-AA-BB-CC-DD-11"
ACCESS[ack + ".3.192.0.2.19"] = 3
device = dev_on_port3(m.poll_switch_and_log_events(1))
check("Qtech DHCP ACK без FDB и шлюза", device.get("mac") == "02:aa:bb:cc:dd:11"
      and device.get("ip") == "192.0.2.19", device)

print(f"\nИТОГО: {'провалено ' + str(len(fails)) if fails else 'все проверки пройдены'}")
sys.exit(1 if fails else 0)
