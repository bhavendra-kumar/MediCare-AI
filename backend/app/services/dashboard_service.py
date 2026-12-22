from concurrent.futures import ThreadPoolExecutor
import heapq
from typing import Any

from app.database.db import (
    appointments_collection,
    reports_collection,
    skin_collection,
)
from app.utils.metrics import track_duration
from app.utils.serializer import serialize_list

_MAX_DASHBOARD_RECORDS = 50


def _extract_report_text(report: dict[str, Any]) -> str:
    analysis = report.get("analysis", "")
    if isinstance(analysis, dict):
        return str(analysis)
    return str(analysis or "")


def _count_abnormal_measurements(report: dict[str, Any]) -> int:
    structured = report.get("structured_analysis")
    if isinstance(structured, dict):
        abnormal_count = structured.get("abnormal_count")
        if isinstance(abnormal_count, int) and abnormal_count > 0:
            return abnormal_count
        measurements = structured.get("measurements") or []
        computed = sum(
            1
            for m in measurements
            if isinstance(m, dict) and m.get("status") in {"High", "Low", "Abnormal"}
        )
        if computed > 0:
            return computed
        return len(structured.get("abnormal_findings") or [])
    return 0


def fetch_dashboard_records(
    user_id: str,
    *,
    reports_col: Any = None,
    skin_col: Any = None,
    appointments_col: Any = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Fetch bounded, projected user records concurrently for dashboard & insights."""
    rep_c = reports_col or reports_collection
    skin_c = skin_col or skin_collection
    apt_c = appointments_col or appointments_collection

    def _load_reports() -> list[dict[str, Any]]:
        return list(
            rep_c.find(
                {"user_id": user_id},
                {"storage_key": 0, "extracted_text": 0},
            )
            .sort("created_at", -1)
            .limit(_MAX_DASHBOARD_RECORDS)
        )

    def _load_skin() -> list[dict[str, Any]]:
        return list(
            skin_c.find(
                {"user_id": user_id},
                {"storage_key": 0},
            )
            .sort("created_at", -1)
            .limit(_MAX_DASHBOARD_RECORDS)
        )

    def _load_appointments() -> list[dict[str, Any]]:
        return list(
            apt_c.find({"user_id": user_id})
            .sort("created_at", -1)
            .limit(_MAX_DASHBOARD_RECORDS)
        )

    with track_duration("db"):
        with ThreadPoolExecutor(max_workers=3) as pool:
            f_rep = pool.submit(_load_reports)
            f_skin = pool.submit(_load_skin)
            f_apt = pool.submit(_load_appointments)
            return f_rep.result(), f_skin.result(), f_apt.result()


def compute_dashboard_from_records(
    reports: list[dict[str, Any]],
    skin: list[dict[str, Any]],
    appointments: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute health score, counts, and recent timeline from pre-fetched records."""
    if not reports and not skin:
        health_score = 0
    else:
        health_score = 100

        for report in reports:
            abnormal_count = _count_abnormal_measurements(report)
            if abnormal_count > 0:
                health_score -= min(20, abnormal_count * 4)
            else:
                analysis_lower = _extract_report_text(report).lower()
                if "high cholesterol" in analysis_lower:
                    health_score -= 10
                if "diabetes" in analysis_lower:
                    health_score -= 15

        for skin_item in skin:
            analysis = skin_item.get("analysis")
            if isinstance(analysis, dict):
                severity = str(analysis.get("severity", "")).lower()
            else:
                severity = str(analysis or "").lower()
            if severity == "high" or "severe" in severity:
                health_score -= 8
            elif severity == "medium":
                health_score -= 3

    timeline: list[dict[str, str]] = []

    for report in reports:
        timeline.append(
            {
                "type": "report",
                "title": f"Report analyzed: {report.get('filename', 'Medical report')}",
                "date": str(report.get("created_at", report.get("date", ""))),
            }
        )

    for item in skin:
        timeline.append(
            {
                "type": "skin",
                "title": "Skin analysis completed",
                "date": str(item.get("created_at", "")),
            }
        )

    for appointment in appointments:
        timeline.append(
            {
                "type": "appointment",
                "title": f"Appointment with {appointment.get('doctor', 'Doctor')}",
                "date": str(appointment.get("created_at", appointment.get("date", ""))),
            }
        )

    recent_timeline = heapq.nlargest(
        10,
        (t for t in timeline if t["date"]),
        key=lambda x: x["date"],
    )

    return {
        "health_score": max(health_score, 0),
        "reports_count": len(reports),
        "appointments_count": len(appointments),
        "skin_analysis_count": len(skin),
        "timeline": recent_timeline,
    }


def generate_dashboard(user_id: str) -> dict[str, Any]:
    reports, skin, appointments = fetch_dashboard_records(user_id)
    return compute_dashboard_from_records(reports, skin, appointments)


def generate_dashboard_overview(user_id: str, language: str = "en") -> dict[str, Any]:
    """Single-pass dashboard overview combining summary, insights, recent reports, and appointments."""
    from app.services.health_insights_service import compute_health_insights_from_records

    reports, skin, appointments = fetch_dashboard_records(user_id)
    summary = compute_dashboard_from_records(reports, skin, appointments)
    insights = compute_health_insights_from_records(
        reports,
        skin,
        appointments,
        summary=summary,
        language=language,
    )

    recent_reports = serialize_list(reports[:4])
    for item in recent_reports:
        item.pop("storage_key", None)

    serialized_apts = serialize_list(appointments)

    return {
        "summary": summary,
        "insights": insights,
        "recent_reports": recent_reports,
        "appointments": serialized_apts,
        "skin_count": len(skin),
    }
