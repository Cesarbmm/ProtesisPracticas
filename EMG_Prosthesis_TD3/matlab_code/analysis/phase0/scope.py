"""Descubrimiento local y evidencia de selección. Ninguna función abre un MAT."""
import csv
import hashlib
import json
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path

CAMPAIGN = "MYO_OPEN_CLOSE_OFFICIAL_V1"
NONHUMAN = re.compile(r"(?:mock|synthetic|sint[eé]tico|fixture|smoke|stress|test|demo|pr[aá]ctica|pilot|simula|validation|temporal|backup|copia)", re.I)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def table(path, records, fallback=()):
    fields = list(dict.fromkeys(k for row in records for k in row)) or list(fallback)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        for row in records:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in row.items()})


def normalize(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def listing(root):
    """No seguir enlaces, junctions ni rutas que salgan de la raíz autorizada."""
    files = {}
    dirs = []
    for parent, subdirs, names in os.walk(root, followlinks=False):
        for name in [*subdirs, *names]:
            path = Path(parent, name)
            stat = path.lstat()
            if path.is_symlink() or getattr(stat, "st_file_attributes", 0) & 1024 or not path.resolve().is_relative_to(root):
                raise ValueError("SOURCE_REPARSE_POINT")
            if name in subdirs:
                dirs.append(path)
            else:
                files[path] = (stat.st_size, stat.st_mtime_ns)
    return files, sorted(dirs)


def select(root, approved):
    registry = rows(root / "participants_registry.csv")
    reservations = rows(root / "session_reservations.csv")
    counts = Counter(r["participant_id"] for r in registry)
    aliases = Counter(normalize(r["optional_alias"]) for r in registry)
    registry = {r["participant_id"]: r for r in registry}
    uuid_counts = Counter(r["session_uuid"] for r in reservations)
    reservation_keys = Counter((r["participant_id"], r["session_id"]) for r in reservations)
    people = {r["participant_id"]: r for r in approved}
    if len(people) != len(approved) or len({r["subject"] for r in approved}) != len(approved):
        raise ValueError("DUPLICATE_APPROVAL")
    selected, decisions = [], []
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        pid = folder.name
        info = registry.get(pid, {})
        alias = normalize(info.get("optional_alias", ""))
        decision = ""
        if NONHUMAN.search(pid) or NONHUMAN.search(alias):
            decision = "EXCLUDED_TEST_OR_AUXILIARY"
        elif len(alias.split()) < 2:
            decision = "EXCLUDED_NO_NOMINAL_ASSOCIATION"
        elif pid not in people or normalize(people[pid]["alias"]) != alias or aliases[alias] != 1 or counts[pid] != 1:
            decision = "PENDING_IDENTITY_REVIEW"
        else:
            try:
                entry = read_json(folder / "participant.json")
                if entry["participant_id"] != pid or normalize(entry["optional_alias"]) != alias:
                    decision = "PENDING_IDENTITY_REVIEW"
            except (OSError, ValueError, KeyError):
                decision = "PENDING_IDENTITY_REVIEW"
        for session in sorted(p for p in folder.iterdir() if p.is_dir()):
            sid = session.name
            reason = decision
            if NONHUMAN.search(sid):
                reason = "EXCLUDED_TEST_OR_AUXILIARY"
            if not reason:
                try:
                    m = read_json(session / "metadata.json")
                    source = m.get("source_info", {})
                    if source.get("source", "").upper() == "MOCK" or m.get("campaign_id") not in (CAMPAIGN, None):
                        reason = "EXCLUDED_OTHER_CAMPAIGN_OR_SOURCE"
                    else:
                        uuid = m.get("session_uuid")
                        matching = [r for r in reservations if (r["participant_id"], r["session_id"], r["session_uuid"], r["campaign_id"]) == (pid, sid, uuid, CAMPAIGN)]
                        if (m.get("participant_id"), m.get("session_id")) != (pid, sid) or len(matching) != 1 or uuid_counts[uuid] != 1 or reservation_keys[pid, sid] != 1 or m.get("campaign_id") != CAMPAIGN or not m.get("participant_confirmed") or source.get("source", "").upper() != "MYOMEX":
                            reason = "PENDING_IDENTITY_REVIEW"
                except (OSError, ValueError, KeyError):
                    reason = "PENDING_IDENTITY_REVIEW"
            decisions.append(dict(path=str(session.relative_to(root)), decision=reason or "ELIGIBLE"))
            if not reason:
                selected.append((people[pid]["subject"], session, m))
    return selected, decisions, reservations


def role(path, session):
    rel = path.relative_to(session)
    if rel.parts[0] == "trials" and re.fullmatch(r"trial_\d+\.mat", path.name, re.I):
        return "trial"
    if rel.parts[0] == "recovery" and path.name == "active_trial.mat":
        return "recovery"
    if path.name == "quality_precheck.mat":
        return "precheck"
    if path.name == "protocol.csv":
        return "protocol"
    if ".tmp" in path.name.lower():
        return "temporary"
    if path.suffix.lower() == ".mat":
        return "other_mat"
    known = {"metadata.json":"metadata","session_manifest.csv":"trial_manifest",
             "session_status.json":"session_status","block_break_events.csv":"block_events",
             "visual_cues_manifest.json":"visual_manifest"}
    if path.name in known:
        return known[path.name]
    return "administrative"
