# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Anthropic Message Batches over the standard library: create, check and download."""

import json

import write_notes as wn


MAX_REQUESTS = 100_000
MAX_BYTES = 256_000_000
URL = "https://api.anthropic.com/v1/messages/batches"


def split(requests):
    """Consecutive groups that each fit one batch's request and size limits."""
    group, size = [], len('{"requests": []}')
    start = size
    for item in requests:
        added = len(json.dumps(item).encode("utf-8")) + 2
        if group and (len(group) >= MAX_REQUESTS or size + added > MAX_BYTES):
            yield group
            group, size = [], start
        group.append(item)
        size += added
    if group:
        yield group


def _object(value):
    if not isinstance(value, dict):
        raise wn.ApiCallError("Anthropic API returned an invalid batch")
    return value


def create(requests, key, timeout):
    return _object(wn.api_fetch(wn.api_request(URL, key, {"requests": requests}), key, timeout))


def status(batch_id, key, timeout):
    return _object(wn.api_fetch(wn.api_request(f"{URL}/{batch_id}", key), key, timeout))


def _lines(response):
    rows = {}
    for line in response.read().split(b"\n"):
        if line.strip():
            row = json.loads(line)
            if not isinstance(row, dict) or not isinstance(row.get("result"), dict):
                raise ValueError("invalid batch result line")
            rows[str(row.get("custom_id"))] = row["result"]
    return rows


def results(url, key, timeout):
    """{custom_id: result}. The key is only ever sent to the Anthropic API host."""
    if not isinstance(url, str) or not url.startswith("https://api.anthropic.com/"):
        raise wn.ApiCallError("Anthropic API returned no usable results address")
    return wn.api_fetch(wn.api_request(url, key), key, timeout, load=_lines)
