#!/usr/bin/env python3
import json
import sys


def exactly_one(entries, key, value):
    matches = [entry for entry in entries if entry.get(key) == value]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one {key}={value}")
    return matches[0]


def require_integer(value, label):
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def validate_rules(document):
    for declaration in document["declarations"]:
        rule = exactly_one(document["rules"], "rule_name", declaration["name"])
        if rule.get("type") != 1:
            raise ValueError("CRUSH rule is not replicated")
        require_integer(rule.get("rule_id"), "rule_id")
        steps = rule.get("steps", [])
        if len(steps) != 3:
            raise ValueError("CRUSH rule must contain exactly take, chooseleaf, and emit")
        if steps[0].get("op") != "take" or steps[0].get("item_name") != "default~" + declaration["device_class"]:
            raise ValueError("CRUSH rule has the wrong class shadow root")
        if steps[1].get("op") != "chooseleaf_firstn" or steps[1].get("num") != 0 or steps[1].get("type") != "host":
            raise ValueError("CRUSH rule must choose all replicas across host buckets")
        if steps[2].get("op") != "emit":
            raise ValueError("CRUSH rule must end with emit")


def validate_pool_structure(document):
    rules = {rule["rule_name"]: rule for rule in document["rules"]}
    for declaration in document["declarations"]:
        pool = exactly_one(document["pools"], "pool_name", declaration["name"])
        if pool.get("type") != 1:
            raise ValueError("pool is not replicated")
        rule_id = require_integer(rules[declaration["name"]].get("rule_id"), "rule_id")
        if require_integer(pool.get("crush_rule"), "crush_rule") != rule_id:
            raise ValueError("pool is not linked to its declared CRUSH rule")
        yield pool


def validate(document, rules_only=False, structure_only=False):
    validate_rules(document)
    if rules_only:
        return
    for pool in validate_pool_structure(document):
        if structure_only:
            continue
        declaration = exactly_one(document["declarations"], "name", pool["pool_name"])
        for key in ["size", "min_size", "pg_num"]:
            if pool.get(key) != declaration[key]:
                raise ValueError(f"pool has the wrong {key}")
        if pool.get("pg_autoscale_mode") != declaration["pg_autoscale_mode"]:
            raise ValueError("pool has the wrong autoscaler mode")
        if set(pool.get("application_metadata", {})) != {declaration["application"]}:
            raise ValueError("pool has an incorrect application label")


def main():
    rules_only = "--rules-only" in sys.argv
    structure_only = "--structure-only" in sys.argv
    if rules_only and structure_only:
        raise SystemExit("choose at most one validation mode")
    try:
        validate(json.load(sys.stdin), rules_only=rules_only, structure_only=structure_only)
    except (ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"invalid Ceph rule or pool policy: {error}")
    print("validated Ceph rule/pool policy")


if __name__ == "__main__":
    main()
