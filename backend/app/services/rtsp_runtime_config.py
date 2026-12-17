from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.schemas import RtspRuntimePreviewResponse, RtspRuntimeSourcePreview

MIN_RTSP_SOURCES = 3
MAX_RTSP_SOURCES = 5


def build_rtsp_runtime_preview(raw_sources_json: str) -> RtspRuntimePreviewResponse:
    raw_value = raw_sources_json.strip()
    if not raw_value:
        return RtspRuntimePreviewResponse(
            configured=False,
            source_count=0,
            valid_count=0,
            items=[],
            issues=["RTSP_SOURCES_JSON is not configured."],
        )

    try:
        parsed = json.loads(raw_value)
    except json.JSONDecodeError as exc:
        return RtspRuntimePreviewResponse(
            configured=True,
            source_count=0,
            valid_count=0,
            items=[],
            issues=[f"RTSP_SOURCES_JSON is invalid JSON: {exc.msg}."],
        )

    if not isinstance(parsed, list):
        return RtspRuntimePreviewResponse(
            configured=True,
            source_count=0,
            valid_count=0,
            items=[],
            issues=["RTSP_SOURCES_JSON must be a JSON array of source objects."],
        )

    response_issues = _source_count_issues(len(parsed))
    seen_names: set[str] = set()
    items = [
        _preview_source(index=index, value=value, seen_names=seen_names)
        for index, value in enumerate(parsed, start=1)
    ]
    return RtspRuntimePreviewResponse(
        configured=True,
        source_count=len(items),
        valid_count=sum(1 for item in items if item.valid),
        items=items,
        issues=response_issues,
    )


def _source_count_issues(source_count: int) -> list[str]:
    if source_count < MIN_RTSP_SOURCES:
        return [f"Configure at least {MIN_RTSP_SOURCES} RTSP sources for MVP field validation."]
    if source_count > MAX_RTSP_SOURCES:
        return [f"Configure no more than {MAX_RTSP_SOURCES} RTSP sources for this MVP profile."]
    return []


def _preview_source(
    *, index: int, value: object, seen_names: set[str]
) -> RtspRuntimeSourcePreview:
    issues: list[str] = []
    if not isinstance(value, dict):
        return RtspRuntimeSourcePreview(
            index=index,
            name="",
            uri_redacted="",
            valid=False,
            issues=["Source entry must be an object with name and uri fields."],
        )

    name = _string_field(value, "name")
    uri = _string_field(value, "uri")
    if not name:
        issues.append("Source name is required.")
    elif name in seen_names:
        issues.append("Source name must be unique; duplicate names would update by name later.")
    else:
        seen_names.add(name)

    if not uri:
        issues.append("RTSP URI is required.")
    else:
        parsed_uri = urlsplit(uri)
        if parsed_uri.scheme not in {"rtsp", "rtsps"}:
            issues.append("RTSP URI must use rtsp:// or rtsps://.")
        if not parsed_uri.netloc:
            issues.append("RTSP URI must include a host.")

    return RtspRuntimeSourcePreview(
        index=index,
        name=name,
        uri_redacted=_redact_rtsp_uri(uri),
        valid=not issues,
        issues=issues,
    )


def _string_field(value: dict[Any, Any], field_name: str) -> str:
    raw_field = value.get(field_name)
    return raw_field.strip() if isinstance(raw_field, str) else ""


def _redact_rtsp_uri(uri: str) -> str:
    if not uri:
        return ""
    parsed = urlsplit(uri)
    hostname = parsed.hostname or ""
    netloc = hostname
    if parsed.port is not None:
        netloc = f"{netloc}:{parsed.port}"

    redacted_query = ""
    if parsed.query:
        redacted_query = urlencode([(key, "<redacted>") for key, _ in parse_qsl(parsed.query, keep_blank_values=True)])
    return urlunsplit((parsed.scheme, netloc, parsed.path, redacted_query, ""))
