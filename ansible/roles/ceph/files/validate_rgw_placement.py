#!/usr/bin/env python3
import json
import sys


PLACEMENT = "default-placement"
POOLS = {
    "STANDARD": "h0me-rgw-buckets-hot",
    "STANDARD_IA": "h0me-rgw-buckets-cold",
}


def exactly_one(entries, key, value):
    matches = [entry for entry in entries if entry.get(key) == value]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one {key}={value}")
    return matches[0]


def validate(document):
    zonegroup = document["zonegroup"]
    if zonegroup.get("default_placement") != PLACEMENT:
        raise ValueError("wrong default RGW placement")
    zonegroup_target = exactly_one(zonegroup.get("placement_targets", []), "name", PLACEMENT)
    if set(zonegroup_target.get("storage_classes", [])) != set(POOLS):
        raise ValueError("wrong RGW storage classes")

    zone_target = exactly_one(document["zone"].get("placement_pools", []), "key", PLACEMENT)["val"]
    if zone_target.get("index_pool") != "h0me-rgw-buckets-index":
        raise ValueError("wrong RGW index pool")
    if zone_target.get("data_extra_pool") != "h0me-rgw-buckets-non-ec":
        raise ValueError("wrong RGW non-EC pool")
    classes = zone_target.get("storage_classes", {})
    if set(classes) != set(POOLS):
        raise ValueError("wrong zone storage classes")
    for storage_class, pool in POOLS.items():
        if classes[storage_class].get("data_pool") != pool:
            raise ValueError(f"wrong {storage_class} data pool")


def service_differences(current, desired):
    if isinstance(current, str):
        if current.strip() in ["", "No services reported"]:
            current = []
        else:
            current = json.loads(current)
    if not isinstance(current, list):
        raise ValueError("RGW service list must be a JSON array")
    if not current:
        return ["service"]
    if len(current) != 1:
        return ["service count"]

    differences = []
    def compare(expected, actual, path):
        if isinstance(expected, dict):
            if not isinstance(actual, dict):
                differences.append(path)
                return
            for key, value in expected.items():
                compare(value, actual.get(key), f"{path}.{key}" if path else key)
        elif path == "spec.rgw_frontend_ssl_certificate" and isinstance(expected, str) and isinstance(actual, str):
            if "".join(expected.split()) != "".join(actual.split()):
                differences.append(path)
        elif expected != actual:
            differences.append(path)

    for key in current[0]:
        if key not in set(desired) | {"events", "status"}:
            differences.append(key)
    for key in current[0].get("spec", {}):
        if key not in set(desired.get("spec", {})) | {"rgw_exit_timeout_secs"}:
            differences.append(f"spec.{key}")
    compare(desired, current[0], "")
    return sorted(differences)


def validate_runtime(document):
    expected_hosts = {
        "ceph-01": "192.168.10.13",
        "ceph-02": "192.168.10.14",
        "ceph-03": "192.168.10.15",
    }
    services = document["services"]
    if len(services) != 1:
        raise ValueError("expected exactly one RGW service")
    service = services[0]
    if service.get("service_type") != "rgw" or service.get("service_name") != "rgw.h0me":
        raise ValueError("unexpected RGW service identity")
    if service.get("placement", {}).get("hosts", []) != list(expected_hosts):
        raise ValueError("wrong RGW service hosts")
    if service.get("networks") != ["192.168.10.0/24"]:
        raise ValueError("wrong RGW service network")
    spec = service.get("spec", {})
    required = {
        "rgw_realm": "default",
        "rgw_zonegroup": "default",
        "rgw_zone": "default",
        "rgw_frontend_port": 9443,
        "ssl": True,
        "only_bind_port_on_networks": True,
    }
    for key, value in required.items():
        if spec.get(key) != value:
            raise ValueError(f"wrong RGW service {key}")
    if not spec.get("rgw_frontend_ssl_certificate"):
        raise ValueError("RGW TLS material is absent")
    if set(spec) - set(required) - {"rgw_frontend_ssl_certificate", "rgw_exit_timeout_secs"}:
        raise ValueError("unexpected RGW service field")

    daemons = document["daemons"]
    if len(daemons) != len(expected_hosts):
        raise ValueError("wrong RGW daemon count")
    if sorted(daemon.get("hostname") for daemon in daemons) != sorted(expected_hosts):
        raise ValueError("wrong RGW daemon hosts")
    for daemon in daemons:
        if (
            daemon.get("service_name") != "rgw.h0me" or
            daemon.get("status_desc") != "running" or
            daemon.get("ip") != expected_hosts[daemon["hostname"]] or
            daemon.get("ports") != [9443]
        ):
            raise ValueError("wrong RGW daemon listener or state")


def main():
    service_diff = "--service-diff" in sys.argv
    runtime = "--runtime" in sys.argv
    if service_diff and runtime:
        raise SystemExit("choose at most one validation mode")
    try:
        document = json.load(sys.stdin)
        if runtime:
            validate_runtime(document)
        elif service_diff:
            differences = service_differences(document["current"], document["desired"])
            if differences:
                print("RGW service differs: " + ", ".join(differences))
                raise SystemExit(2)
        else:
            validate(document)
    except (ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"invalid RGW configuration: {error}")
    print("validated RGW configuration")


if __name__ == "__main__":
    main()
