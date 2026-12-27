"""Standard OTLP/HTTP (JSON & Protobuf) parsers and optional loopback listener."""

from __future__ import annotations

import json
import struct
import threading
from collections.abc import Callable, Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import cast
from urllib.parse import parse_qs, urlparse

from guardian.core.redaction import redact_text, redact_value
from guardian.modules.monitoring.application.schemas import (
    ObservationSeverity,
    OtlpIngestRequest,
)


def _extract_otlp_attr_value(val_obj: object) -> object:
    if not isinstance(val_obj, dict):
        return val_obj
    for key in ("stringValue", "intValue", "doubleValue", "boolValue"):
        if key in val_obj:
            return val_obj[key]
    return str(val_obj)


def _parse_otlp_kv_list(raw_attrs: object) -> dict[str, object]:
    out: dict[str, object] = {}
    if not isinstance(raw_attrs, list):
        return out
    for item in raw_attrs:
        if not isinstance(item, dict):
            continue
        k = str(item.get("key") or "").strip()
        if not k:
            continue
        out[k] = _extract_otlp_attr_value(item.get("value"))
    return cast(dict[str, object], redact_value(out))


def _nano_duration_ms(start_raw: object, end_raw: object) -> float:
    try:
        start_ns = int(str(start_raw or 0))
        end_ns = int(str(end_raw or 0))
    except ValueError:
        return 0.0
    if end_ns <= start_ns:
        return 0.0
    return round((end_ns - start_ns) / 1_000_000.0, 2)


def _span_status_to_severity(status_obj: object) -> tuple[ObservationSeverity, str, str]:
    if not isinstance(status_obj, dict):
        return "info", "OK", ""
    code_raw = status_obj.get("code")
    msg = str(status_obj.get("message") or "").strip()
    is_err = code_raw in (2, "2", "STATUS_CODE_ERROR", "ERROR")
    if is_err:
        return "error", "ERROR", redact_text(msg)
    return "info", "OK", redact_text(msg)


def parse_otlp_traces_json(
    payload: Mapping[str, object],
    *,
    default_project_id: str | None = None,
) -> list[OtlpIngestRequest]:
    """Parse standard OTLP/HTTP `resourceSpans` JSON into Guardian OTLP requests."""
    requests: list[OtlpIngestRequest] = []
    resource_spans = payload.get("resourceSpans")
    if not isinstance(resource_spans, list):
        return requests

    for rspan in resource_spans:
        if not isinstance(rspan, dict):
            continue
        resource = rspan.get("resource")
        res_attrs = (
            _parse_otlp_kv_list(resource.get("attributes")) if isinstance(resource, dict) else {}
        )
        service_name = str(res_attrs.get("service.name") or "unknown-service")[:120]
        project_id = str(res_attrs.get("guardian.project_id") or default_project_id or "").strip()
        if not project_id:
            continue

        scope_spans = rspan.get("scopeSpans")
        if not isinstance(scope_spans, list):
            continue
        for sspan in scope_spans:
            if not isinstance(sspan, dict):
                continue
            spans = sspan.get("spans")
            if not isinstance(spans, list):
                continue
            for span in spans:
                if not isinstance(span, dict):
                    continue
                span_name = str(span.get("name") or "span")[:240]
                trace_id = str(span.get("traceId") or "")[:64] or None
                span_id = str(span.get("spanId") or "")[:32] or None
                parent_span_id = str(span.get("parentSpanId") or "")[:32] or None
                duration_ms = _nano_duration_ms(
                    span.get("startTimeUnixNano"),
                    span.get("endTimeUnixNano"),
                )
                severity, status_code, status_msg = _span_status_to_severity(span.get("status"))
                span_attrs = _parse_otlp_kv_list(span.get("attributes"))

                events = span.get("events")
                event_msg = ""
                if isinstance(events, list):
                    for ev in events:
                        if not isinstance(ev, dict):
                            continue
                        ev_attrs = _parse_otlp_kv_list(ev.get("attributes"))
                        exc_msg = ev_attrs.get("exception.message") or ev_attrs.get(
                            "exception.stacktrace"
                        )
                        if exc_msg:
                            event_msg = str(exc_msg)
                            severity = "error"
                            status_code = "ERROR"
                            break

                msg = status_msg or event_msg or f"OTLP span {span_name} ({duration_ms}ms)"
                merged_attrs: dict[str, object] = {**res_attrs, **span_attrs}
                if span.get("startTimeUnixNano") is not None:
                    merged_attrs["start_time_unix_nano"] = str(span.get("startTimeUnixNano"))

                requests.append(
                    OtlpIngestRequest(
                        project_id=project_id,
                        service_name=service_name,
                        severity=severity,
                        message=redact_text(msg)[:4000],
                        attributes=merged_attrs,
                        trace_id=trace_id,
                        span_id=span_id,
                        parent_span_id=parent_span_id,
                        span_name=span_name,
                        duration_ms=duration_ms,
                        status_code=status_code,
                    )
                )
    return requests


def parse_otlp_logs_json(
    payload: Mapping[str, object],
    *,
    default_project_id: str | None = None,
) -> list[OtlpIngestRequest]:
    """Parse standard OTLP/HTTP `resourceLogs` JSON into Guardian OTLP requests."""
    requests: list[OtlpIngestRequest] = []
    resource_logs = payload.get("resourceLogs")
    if not isinstance(resource_logs, list):
        return requests

    for rlog in resource_logs:
        if not isinstance(rlog, dict):
            continue
        resource = rlog.get("resource")
        res_attrs = (
            _parse_otlp_kv_list(resource.get("attributes")) if isinstance(resource, dict) else {}
        )
        service_name = str(res_attrs.get("service.name") or "unknown-service")[:120]
        project_id = str(res_attrs.get("guardian.project_id") or default_project_id or "").strip()
        if not project_id:
            continue

        scope_logs = rlog.get("scopeLogs")
        if not isinstance(scope_logs, list):
            continue
        for slog in scope_logs:
            if not isinstance(slog, dict):
                continue
            records = slog.get("logRecords")
            if not isinstance(records, list):
                continue
            for rec in records:
                if not isinstance(rec, dict):
                    continue
                sev_text = str(rec.get("severityText") or "").upper()
                sev_num_raw = rec.get("severityNumber")
                sev_num = int(str(sev_num_raw)) if isinstance(sev_num_raw, int) else 9
                severity: ObservationSeverity = "info"
                if sev_num >= 21 or "FATAL" in sev_text or "CRITICAL" in sev_text:
                    severity = "critical"
                elif sev_num >= 17 or "ERROR" in sev_text:
                    severity = "error"
                elif sev_num >= 13 or "WARN" in sev_text:
                    severity = "warning"

                body = rec.get("body")
                msg_raw = (
                    str(_extract_otlp_attr_value(body))
                    if isinstance(body, dict)
                    else str(body or "OTLP log record")
                )
                rec_attrs = _parse_otlp_kv_list(rec.get("attributes"))
                requests.append(
                    OtlpIngestRequest(
                        project_id=project_id,
                        service_name=service_name,
                        severity=severity,
                        message=redact_text(msg_raw)[:4000],
                        attributes={**res_attrs, **rec_attrs},
                        trace_id=str(rec.get("traceId") or "")[:64] or None,
                        span_id=str(rec.get("spanId") or "")[:32] or None,
                    )
                )
    return requests


def _read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while pos < len(buf):
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, pos
        shift += 7
        if shift > 63:
            raise ValueError("Malformed protobuf varint.")
    raise ValueError("Truncated protobuf varint.")


def _iter_pb_fields(buf: bytes) -> list[tuple[int, int, bytes | int]]:
    fields: list[tuple[int, int, bytes | int]] = []
    pos = 0
    while pos < len(buf):
        tag, pos = _read_varint(buf, pos)
        field_num = tag >> 3
        wire_type = tag & 0x07
        if wire_type == 0:
            val, pos = _read_varint(buf, pos)
            fields.append((field_num, wire_type, val))
        elif wire_type == 1:
            if pos + 8 > len(buf):
                raise ValueError("Truncated 64-bit protobuf field.")
            val64 = struct.unpack("<Q", buf[pos : pos + 8])[0]
            pos += 8
            fields.append((field_num, wire_type, int(val64)))
        elif wire_type == 2:
            length, pos = _read_varint(buf, pos)
            if pos + length > len(buf):
                raise ValueError("Truncated length-delimited protobuf field.")
            fields.append((field_num, wire_type, buf[pos : pos + length]))
            pos += length
        elif wire_type == 5:
            if pos + 4 > len(buf):
                raise ValueError("Truncated 32-bit protobuf field.")
            val32 = struct.unpack("<I", buf[pos : pos + 4])[0]
            pos += 4
            fields.append((field_num, wire_type, int(val32)))
        else:
            raise ValueError(f"Unsupported protobuf wire type {wire_type}.")
    return fields


def _decode_pb_kv(raw: bytes) -> tuple[str, object] | None:
    key = ""
    val: object = ""
    for fnum, wtype, fval in _iter_pb_fields(raw):
        if fnum == 1 and wtype == 2 and isinstance(fval, bytes):
            key = fval.decode("utf-8", errors="replace")
        elif fnum == 2 and wtype == 2 and isinstance(fval, bytes):
            for av_num, av_type, av_val in _iter_pb_fields(fval):
                if av_num == 1 and av_type == 2 and isinstance(av_val, bytes):
                    val = av_val.decode("utf-8", errors="replace")
                elif av_num == 2 and av_type == 0 and isinstance(av_val, int):
                    val = bool(av_val)
                elif av_num == 3 and av_type == 0 and isinstance(av_val, int):
                    val = av_val
    return (key, val) if key else None


def parse_otlp_protobuf_traces(
    raw_bytes: bytes,
    *,
    default_project_id: str | None = None,
) -> list[OtlpIngestRequest]:
    """Decode OTLP `ExportTraceServiceRequest` wire bytes without external protobuf deps."""
    requests: list[OtlpIngestRequest] = []
    for fnum, wtype, fval in _iter_pb_fields(raw_bytes):
        if fnum != 1 or wtype != 2 or not isinstance(fval, bytes):
            continue
        res_attrs: dict[str, object] = {}
        scope_bytes_list: list[bytes] = []
        for rs_num, rs_type, rs_val in _iter_pb_fields(fval):
            if rs_num == 1 and rs_type == 2 and isinstance(rs_val, bytes):
                for r_num, r_type, r_val in _iter_pb_fields(rs_val):
                    if r_num == 1 and r_type == 2 and isinstance(r_val, bytes):
                        kv = _decode_pb_kv(r_val)
                        if kv is not None:
                            res_attrs[kv[0]] = kv[1]
            elif rs_num == 2 and rs_type == 2 and isinstance(rs_val, bytes):
                scope_bytes_list.append(rs_val)

        service_name = str(res_attrs.get("service.name") or "unknown-service")[:120]
        project_id = str(res_attrs.get("guardian.project_id") or default_project_id or "").strip()
        if not project_id:
            continue

        for scope_bytes in scope_bytes_list:
            for ss_num, ss_type, ss_val in _iter_pb_fields(scope_bytes):
                if ss_num != 2 or ss_type != 2 or not isinstance(ss_val, bytes):
                    continue
                trace_id: str | None = None
                span_id: str | None = None
                parent_span_id: str | None = None
                span_name = "span"
                start_ns = 0
                end_ns = 0
                span_attrs: dict[str, object] = {}
                severity: ObservationSeverity = "info"
                status_code = "OK"
                status_msg = ""

                for sp_num, sp_type, sp_val in _iter_pb_fields(ss_val):
                    if sp_num == 1 and sp_type == 2 and isinstance(sp_val, bytes):
                        trace_id = sp_val.hex()[:64]
                    elif sp_num == 2 and sp_type == 2 and isinstance(sp_val, bytes):
                        span_id = sp_val.hex()[:32]
                    elif sp_num == 4 and sp_type == 2 and isinstance(sp_val, bytes):
                        parent_span_id = sp_val.hex()[:32]
                    elif sp_num == 5 and sp_type == 2 and isinstance(sp_val, bytes):
                        span_name = sp_val.decode("utf-8", errors="replace")[:240]
                    elif sp_num == 7 and sp_type == 1 and isinstance(sp_val, int):
                        start_ns = sp_val
                    elif sp_num == 8 and sp_type == 1 and isinstance(sp_val, int):
                        end_ns = sp_val
                    elif sp_num == 9 and sp_type == 2 and isinstance(sp_val, bytes):
                        kv = _decode_pb_kv(sp_val)
                        if kv is not None:
                            span_attrs[kv[0]] = kv[1]
                    elif sp_num == 15 and sp_type == 2 and isinstance(sp_val, bytes):
                        for st_num, st_type, st_val in _iter_pb_fields(sp_val):
                            if st_num == 2 and st_type == 2 and isinstance(st_val, bytes):
                                status_msg = redact_text(st_val.decode("utf-8", errors="replace"))
                            elif st_num == 3 and st_type == 0 and st_val == 2:
                                severity = "error"
                                status_code = "ERROR"

                duration_ms = (
                    round((end_ns - start_ns) / 1_000_000.0, 2) if end_ns > start_ns else 0.0
                )
                merged_attrs = cast(dict[str, object], redact_value({**res_attrs, **span_attrs}))
                if start_ns:
                    merged_attrs["start_time_unix_nano"] = str(start_ns)
                msg = status_msg or f"OTLP span {span_name} ({duration_ms}ms)"
                requests.append(
                    OtlpIngestRequest(
                        project_id=project_id,
                        service_name=service_name,
                        severity=severity,
                        message=redact_text(msg)[:4000],
                        attributes=merged_attrs,
                        trace_id=trace_id,
                        span_id=span_id,
                        parent_span_id=parent_span_id,
                        span_name=span_name,
                        duration_ms=duration_ms,
                        status_code=status_code,
                    )
                )
    return requests


class LoopbackOtlpHttpServer:
    """Opt-in 127.0.0.1 OTLP/HTTP receiver forwarding spans/logs into Guardian."""

    def __init__(
        self,
        *,
        port: int = 4318,
        on_ingest: Callable[[list[OtlpIngestRequest]], int],
    ) -> None:
        self._port = port
        self._on_ingest = on_ingest
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def bound_port(self) -> int:
        if self._server is None:
            return self._port
        return int(self._server.server_address[1])

    def start(self) -> None:
        on_ingest = self._on_ingest

        class _OtlpHandler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                parsed = urlparse(self.path)
                qs = parse_qs(parsed.query)
                default_pid = qs.get("project_id", [None])[0]
                content_len = min(int(self.headers.get("Content-Length") or 0), 2_000_000)
                raw = self.rfile.read(content_len) if content_len > 0 else b""
                ctype = (self.headers.get("Content-Type") or "").lower()

                try:
                    items: list[OtlpIngestRequest]
                    if "protobuf" in ctype and parsed.path.endswith("/v1/traces"):
                        items = parse_otlp_protobuf_traces(raw, default_project_id=default_pid)
                    else:
                        data = cast(dict[str, object], json.loads(raw.decode("utf-8")))
                        if parsed.path.endswith("/v1/traces"):
                            items = parse_otlp_traces_json(data, default_project_id=default_pid)
                        elif parsed.path.endswith("/v1/logs"):
                            items = parse_otlp_logs_json(data, default_project_id=default_pid)
                        else:
                            self.send_response(404)
                            self.end_headers()
                            return
                    count = on_ingest(items) if items else 0
                except Exception:
                    self.send_response(400)
                    self.end_headers()
                    return

                resp_bytes = json.dumps({"accepted": count}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp_bytes)))
                self.end_headers()
                self.wfile.write(resp_bytes)

            def log_message(self, format: str, *args: object) -> None:
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", self._port), _OtlpHandler)
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="guardian-otlp-http",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
