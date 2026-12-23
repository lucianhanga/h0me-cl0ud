#!/usr/bin/env python3
import json
import re
import sys


ENTITY = "client.cmp-01"
POOLS = ("h0me-ssd", "h0me-hdd")
EXPECTED_OSD_CAPS = sorted(f"profile rbd pool={pool}" for pool in POOLS)
NBD_DEVICE = re.compile(r"/dev/nbd[0-9]+\Z")


def validate_auth(document):
    if not isinstance(document, list) or len(document) != 1:
        raise ValueError("Exactly one CephX identity is required")
    identity = document[0]
    if identity.get("entity") != ENTITY:
        raise ValueError("Unexpected CephX identity")
    if not isinstance(identity.get("key"), str) or not identity["key"]:
        raise ValueError("The CephX identity has no usable key")
    caps = identity.get("caps")
    if not isinstance(caps, dict) or set(caps) != {"mon", "osd"}:
        raise ValueError("CephX capabilities must contain only mon and osd")
    if caps["mon"] != "profile rbd":
        raise ValueError("The monitor capability is not the RBD profile")
    if isinstance(caps["osd"], str):
        osd_caps = [capability.strip() for capability in caps["osd"].split(",")]
    elif isinstance(caps["osd"], list):
        osd_caps = caps["osd"]
    else:
        raise ValueError("OSD capabilities have an invalid format")
    if sorted(osd_caps) != EXPECTED_OSD_CAPS:
        raise ValueError("OSD capabilities do not match the approved pools")


def missing_auth_entity(result):
    output = f"{result.get('stdout', '')} {result.get('stderr', '')}".lower()
    return result.get("rc") != 0 and "enoent" in output and "client.cmp-01" in output


def require_image_absent(document, image):
    if not isinstance(document, list) or not all(isinstance(name, str) for name in document):
        raise ValueError("RBD image inventory must be a list of names")
    if image in document:
        raise ValueError("The disposable RBD image still exists")


def key_type(document):
    secrets = document.get("data", {}).get("secrets", [])
    matches = [
        secret for secret in secrets
        if secret.get("entity", {}).get("type_str") == "client"
        and secret["entity"].get("id") == "cmp-01"
    ]
    if len(matches) != 1:
        raise ValueError("Expected exactly one cmp-01 key record")
    key_type = matches[0].get("auth", {}).get("key", {}).get("type_str")
    if key_type not in {"aes", "aes256k"}:
        raise ValueError("Unknown cmp-01 key type")
    return key_type


def matching_devices(document, pool, image):
    if not isinstance(document, list):
        raise ValueError("RBD device inventory must be a list")
    return [
        entry for entry in document
        if entry.get("pool") == pool and entry.get("image") == image
    ]


def mapped_device(document, pool, image):
    matches = matching_devices(document, pool, image)
    if len(matches) != 1:
        raise ValueError("Expected exactly one matching RBD device")
    device = matches[0].get("device")
    if not isinstance(device, str) or not NBD_DEVICE.fullmatch(device):
        raise ValueError("The matching RBD device path is invalid")
    return device


def require_no_device(document, pool, image):
    if matching_devices(document, pool, image):
        raise ValueError("A matching RBD device is still mapped")


def main():
    if len(sys.argv) == 2 and sys.argv[1] == "auth":
        validate_auth(json.load(sys.stdin))
        print("CephX capabilities match the approved RBD scope")
        return
    if len(sys.argv) == 2 and sys.argv[1] == "key-type":
        print(key_type(json.load(sys.stdin)))
        return
    if len(sys.argv) == 2 and sys.argv[1] == "auth-missing":
        print("true" if missing_auth_entity(json.load(sys.stdin)) else "false")
        return
    if len(sys.argv) == 3 and sys.argv[1] == "image-absent":
        require_image_absent(json.load(sys.stdin), sys.argv[2])
        print("The disposable RBD image is absent")
        return
    if len(sys.argv) == 4 and sys.argv[1] == "device":
        print(mapped_device(json.load(sys.stdin), sys.argv[2], sys.argv[3]))
        return
    if len(sys.argv) == 4 and sys.argv[1] == "absent":
        require_no_device(json.load(sys.stdin), sys.argv[2], sys.argv[3])
        print("No matching RBD device is mapped")
        return
    raise ValueError("Usage: validate_rbd_state.py auth | key-type | auth-missing | image-absent IMAGE | device POOL IMAGE | absent POOL IMAGE")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, json.JSONDecodeError) as error:
        sys.exit(str(error))
