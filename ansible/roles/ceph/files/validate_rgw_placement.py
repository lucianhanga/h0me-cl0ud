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
        elif expected != actual:
            differences.append(path)

    compare(desired, current[0], "")
    return differences


def main():
    service_diff = "--service-diff" in sys.argv
    try:
        document = json.load(sys.stdin)
        if service_diff:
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
