from typing import Any

from app.database.db import (
    appointments_collection,
    reports_collection,
    skin_collection,
)


def _extract_report_text(report: dict[str, Any]) -> str:
    analysis = report.get("analysis", "")
    if isinstance(analysis, dict):
        return str(analysis)
    return str(analysis or "")


def _count_abnormal_measurements(report: dict[str, Any]) -> int:
    structured = report.get("structured_analysis")
    if isinstance(structured, dict):
        measurements = structured.get("measurements") or []
        abnormal_count = sum(
            1
            for m in measurements
            if isinstance(m, dict) and m.get("status") in {"High", "Low", "Abnormal"}
        )
        if abnormal_count > 0:
            return abnormal_count
        return len(structured.get("abnormal_findings") or [])
    return 0


def generate_dashboard(user_id: str) -> dict[str, Any]:
    reports = list(reports_collection.find({"user_id": user_id}))
    skin = list(skin_collection.find({"user_id": user_id}))
    appointments = list(appointments_collection.find({"user_id": user_id}))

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

    timeline = sorted(
        [t for t in timeline if t["date"]],
        key=lambda x: x["date"],
        reverse=True,
    )

    return {
        "health_score": max(health_score, 0),
        "reports_count": len(reports),
        "appointments_count": len(appointments),
        "skin_analysis_count": len(skin),
        "timeline": timeline[:10],
    }
