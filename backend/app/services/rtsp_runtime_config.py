from __future__ import annotations

import json
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import VideoSource
from app.schemas import (
    RtspRuntimeImportItem,
    RtspRuntimeImportResponse,
    RtspRuntimePreviewResponse,
    RtspRuntimeSourcePreview,
)

MIN_RTSP_SOURCES = 3
MAX_RTSP_SOURCES = 5


class RtspRuntimeImportError(ValueError):
    def __init__(self, issues: list[str], *, conflict: bool = False) -> None:
        super().__init__("; ".join(issues))
        self.issues = issues
        self.conflict = conflict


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


def import_rtsp_runtime_sources(
    db: Session, raw_sources_json: str, default_frame_sample_rate: float
) -> RtspRuntimeImportResponse:
    preview = build_rtsp_runtime_preview(raw_sources_json)
    blocking_issues = [*preview.issues]
    for item in preview.items:
        blocking_issues.extend(f"Source {item.index}: {issue}" for issue in item.issues)
    if not preview.configured or blocking_issues or preview.valid_count != preview.source_count:
        raise RtspRuntimeImportError(blocking_issues or ["RTSP_SOURCES_JSON is not importable."])

    source_definitions = _source_definitions(raw_sources_json)
    existing_by_name = _existing_sources_by_name(db, [source["name"] for source in source_definitions])
    running_sources = [name for name, source in existing_by_name.items() if source.status == "running"]
    if running_sources:
        running_names = ", ".join(sorted(running_sources))
        raise RtspRuntimeImportError(
            [f"Stop running RTSP sources before updating them: {running_names}."],
            conflict=True,
        )

    created_count = 0
    updated_count = 0
    imported_items: list[RtspRuntimeImportItem] = []
    for source_definition in source_definitions:
        existing_source = existing_by_name.get(source_definition["name"])
        if existing_source is None:
            source = VideoSource(
                name=source_definition["name"],
                source_type="rtsp",
                uri=source_definition["uri"],
                frame_sample_rate=default_frame_sample_rate,
            )
            db.add(source)
            db.flush()
            action: Literal["created", "updated"] = "created"
            created_count += 1
        else:
            existing_source.source_type = "rtsp"
            existing_source.uri = source_definition["uri"]
            existing_source.status = "registered"
            existing_source.last_error = None
            source = existing_source
            action = "updated"
            updated_count += 1
        imported_items.append(
            RtspRuntimeImportItem(
                source_id=source.id,
                name=source.name,
                action=action,
                uri_redacted=_redact_rtsp_uri(source_definition["uri"]),
            )
        )

    db.commit()
    return RtspRuntimeImportResponse(
        success=True,
        imported_count=len(imported_items),
        created_count=created_count,
        updated_count=updated_count,
        items=imported_items,
        message="RTSP runtime sources imported. Streams were not started automatically.",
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
        redacted_query = urlencode(
            [(key, "<redacted>") for key, _ in parse_qsl(parsed.query, keep_blank_values=True)]
        )
    return urlunsplit((parsed.scheme, netloc, parsed.path, redacted_query, ""))


def _source_definitions(raw_sources_json: str) -> list[dict[str, str]]:
    parsed = json.loads(raw_sources_json.strip())
    return [
        {"name": _string_field(value, "name"), "uri": _string_field(value, "uri")}
        for value in parsed
        if isinstance(value, dict)
    ]


def _existing_sources_by_name(db: Session, names: list[str]) -> dict[str, VideoSource]:
    if not names:
        return {}
    sources = db.scalars(select(VideoSource).where(VideoSource.name.in_(names))).all()
    return {source.name: source for source in sources}
