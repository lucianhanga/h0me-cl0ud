#!/usr/bin/env python3
import json
import sys


def matching_ids(metadata, hostname, path):
    return [
        entry["id"]
        for entry in metadata
        if entry.get("hostname") == hostname and path in entry.get("device_paths", "")
    ]


def require_unique(values, label):
    if len(values) != len(set(values)):
        raise ValueError(f"duplicate {label}")


def validate(document):
    metadata = document["metadata"]
    baseline_hostname = document["baseline_hostname"]
    target_hostname = document["target_hostname"]
    baseline_devices = document["baseline_devices"]
    target_devices = document["target_devices"]
    baseline_osds = document["baseline_osds"]
    expected_cluster_osds = document["expected_cluster_osds"]

    if len(baseline_devices) != baseline_osds or not target_devices:
        raise ValueError("baseline or target inventory size mismatch")
    if expected_cluster_osds != baseline_osds + len(target_devices):
        raise ValueError("final OSD count does not match baseline plus approved devices")

    metadata_ids = [entry["id"] for entry in metadata]
    require_unique(metadata_ids, "OSD identifiers")

    baseline_ids = []
    for device in baseline_devices:
        matches = matching_ids(metadata, baseline_hostname, device["path"])
        if len(matches) != 1:
            raise ValueError("each original baseline device must have exactly one OSD")
        baseline_ids.extend(matches)
    require_unique(baseline_ids, "baseline OSD assignments")

    target_ids = []
    for device in target_devices:
        matches = matching_ids(metadata, target_hostname, device["path"])
        if len(matches) > 1:
            raise ValueError("an approved target device has duplicate OSDs")
        target_ids.extend(matches)
    require_unique(target_ids, "target OSD assignments")

    expected_ids = set(baseline_ids) | set(target_ids)
    if set(metadata_ids) != expected_ids:
        raise ValueError("cluster contains missing or unexpected OSD identities")

    return {"baseline": len(baseline_ids), "registered_targets": len(target_ids)}


def main():
    try:
        validate(json.load(sys.stdin))
    except (ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"invalid or unexpected OSD inventory: {error}")
    print("validated exact OSD inventory")


if __name__ == "__main__":
    main()
