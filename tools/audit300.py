"""Read-only audit of local pair 270, 299, 300 and 301 JSON exports."""

import argparse
import json
import struct
from collections import Counter
from pathlib import Path


def word(data, offset):
    if offset + 4 > len(data):
        raise ValueError(f"truncated word at offset {offset}")
    return struct.unpack_from(">I", data, offset)[0]


def parse300(body):
    """Offsets start after the 21-byte prefix. Preserve unknown bytes."""
    if len(body) < 19:
        raise ValueError("short pair 300 header")
    stamp, parent, kind, scalar, n = struct.unpack_from(">IIBII", body)
    pos = 17 + 4 * n
    if pos + 2 > len(body):
        raise ValueError("truncated parameter array")
    size = struct.unpack_from(">H", body, pos)[0]
    end = pos + 2 + size
    tail = body[end:]
    if len(tail) < 27:
        raise ValueError("truncated label or reference fields")
    count = word(tail, 23)
    minimum = 27 + 14 * count + 56
    if len(tail) < minimum:
        raise ValueError("truncated nested blocks or trailer")
    return dict(
        stamp=stamp, parent=parent, kind=kind, scalar=scalar,
        params=struct.unpack_from(f">{n}I", body, 17),
        label=body[pos + 2:end].decode("latin1"),
        primary301=word(tail, 1), optional299=word(tail, 5),
        secondary301=word(tail, 13), block_count=count,
        extra_bytes=len(tail) - minimum, raw_tail=tail,
    )


def records(folder, pair):
    path = folder / f"pair{pair}_raw_records.json"
    seen = set()
    for row in json.loads(path.read_text(encoding="utf-8")):
        key = row["id"]
        if key in seen:
            raise ValueError(f"duplicate record {pair}/{key}")
        seen.add(key)
        body = bytes.fromhex(row["body"])
        if "len" in row and len(body) + 21 != row["len"]:
            raise ValueError(f"length mismatch at {pair}/{key}")
        yield key, body


def ownership(rows):
    owners = {k: {} for k in (299, 301, 300, 274, 440)}
    for parent, body in rows:
        pos = 30
        for pair, links in owners.items():
            if pair == 440:
                pos += 4  # scalar before the last count
            n = word(body, pos)
            pos += 4
            end = pos + 4 * n
            if end > len(body):
                raise ValueError(f"truncated list {pair} in parent {parent}")
            for (child,) in struct.iter_unpack(">I", body[pos:end]):
                if child in links:
                    raise ValueError(f"duplicate owner for {pair}/{child}")
                links[child] = parent
            pos = end
        if pos + 4 != len(body):
            raise ValueError(f"unexpected parent length at {parent}")
    return owners


def audit(folder, include_labels=False):
    owners = ownership(records(folder, 270))
    back = {k: {i: word(b, 4) for i, b in records(folder, k)}
            for k in (299, 301)}
    counts, kinds = Counter(), Counter()
    labels, extras, seen = [], {}, set()
    for key, body in records(folder, 300):
        seen.add(key)
        record = parse300(body)
        kinds[record["kind"]] += 1
        if record["label"]:
            counts["labels"] += 1
            if include_labels:
                labels.append([key, record["kind"], record["label"]])
        if record["extra_bytes"]:
            extras[key] = [record["kind"], record["extra_bytes"]]
        parent = owners[300].get(key)
        if parent is None:
            counts["unlisted_nonzero" if record["parent"] else "unlisted_zero"] += 1
            continue
        counts["listed_present"] += 1
        counts["parent_match"] += int(parent == record["parent"])
        for field, pair in (("primary301", 301), ("optional299", 299), ("secondary301", 301)):
            target = record[field]
            if not target:
                continue
            counts[field] += 1
            if target not in back[pair]:
                status = "missing"
            elif owners[pair].get(target) == parent == back[pair][target]:
                status = "same_parent"
            else:
                status = "ownership_mismatch"
            counts[f"{field}_{status}"] += 1
    result = dict(records=len(seen), listed=len(owners[300]),
                  missing_ids=sorted(owners[300].keys() - seen), checks=counts,
                  kinds=dict(sorted(kinds.items())), extended_records=extras)
    if include_labels:
        result["labels"] = labels
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--labels", action="store_true", help="include local label text in JSON")
    args = parser.parse_args()
    print(json.dumps(audit(args.directory, args.labels), indent=2))
