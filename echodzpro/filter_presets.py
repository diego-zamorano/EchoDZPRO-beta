"""Portable, bounded filter recipes without acquisition-specific references."""
import json
from .processing import Stack, Operation
from .horizon_layers import MUTES
from . import migration

LIMIT = 256 * 1024


def portable(stack):
    if not stack.layers:
        raise ValueError("Add a filter before saving a preset.")
    for layer in stack.layers:
        op = layer.operation
        if op in MUTES or op is Operation.EXCLUDE or op in migration.PARAMS:
            raise ValueError(f"{op} depends on the source profile and cannot be saved in a preset.")
    return stack


def encode(stack):
    recipe = Stack().paste(portable(stack))
    raw = json.dumps({"format":"EchoDZPRO filters", "schema":1, "recipe":recipe.dump()},
                     allow_nan=False, indent=2).encode()
    if len(raw) > LIMIT:
        raise ValueError("Preset is too large.")
    return raw


def read(path):
    def unique(items):
        obj = dict(items)
        if len(obj) != len(items):
            raise ValueError("Duplicate preset field.")
        return obj
    with open(path,"rb") as stream:
        raw = stream.read(LIMIT+1)
    if len(raw) > LIMIT:
        raise ValueError("Preset is too large.")
    try:
        data = json.loads(raw, object_pairs_hook=unique)
        if (not isinstance(data,dict) or set(data) != {"format","schema","recipe"}
                or data["format"] != "EchoDZPRO filters" or type(data["schema"]) is not int
                or data["schema"] != 1):
            raise ValueError("Unsupported filter preset.")
        return portable(Stack.load(data["recipe"]))
    except (KeyError, TypeError, OverflowError, RecursionError, AttributeError, IndexError) as exc:
        raise ValueError("Invalid filter preset.") from exc
