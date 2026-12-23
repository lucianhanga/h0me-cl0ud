#!/usr/bin/env python3
import json
import sys


EXPECTED = {
    "client.glance": ["h0me-openstack-images"],
    "client.cinder": ["h0me-openstack-volumes"],
    "client.nova": ["h0me-openstack-vms", "h0me-openstack-volumes"],
}


def expected_osd_caps(entity):
    return sorted(f"profile rbd pool={pool}" for pool in EXPECTED[entity])


def validate_auth(document, entity):
    if entity not in EXPECTED:
        raise ValueError("Unexpected OpenStack Ceph identity")
    if not isinstance(document, list) or len(document) != 1:
        raise ValueError("Exactly one CephX identity is required")
    identity = document[0]
    if identity.get("entity") != entity:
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
    if sorted(osd_caps) != expected_osd_caps(entity):
        raise ValueError("OSD capabilities do not match the approved pools")


def key_type(document, entity_id):
    if not entity_id.startswith(("glance", "cinder", "nova")):
        raise ValueError("Unexpected OpenStack Ceph identity")
    secrets = document.get("data", {}).get("secrets", [])
    matches = [
        secret for secret in secrets
        if secret.get("entity", {}).get("type_str") == "client"
        and secret["entity"].get("id") == entity_id
    ]
    if len(matches) != 1:
        raise ValueError("Expected exactly one matching key record")
    key_type = matches[0].get("auth", {}).get("key", {}).get("type_str")
    if key_type != "aes256k":
        raise ValueError("OpenStack Ceph clients require aes256k")
    return key_type


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "auth":
        validate_auth(json.load(sys.stdin), sys.argv[2])
        print("CephX capabilities match the approved OpenStack scope")
        return
    if len(sys.argv) == 3 and sys.argv[1] == "key-type":
        print(key_type(json.load(sys.stdin), sys.argv[2]))
        return
    raise ValueError("Usage: validate_openstack_ceph.py auth ENTITY | key-type ID")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        sys.exit(str(error))
