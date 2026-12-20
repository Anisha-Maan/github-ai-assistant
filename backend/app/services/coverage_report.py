"""Read existing coverage reports from repository files when present."""
import json
import xml.etree.ElementTree as ET


def parse_coverage(path: str, content: str) -> dict | None:
    try:
        if path.endswith(".xml"):
            rate = ET.fromstring(content).attrib.get("line-rate")
            percent = float(rate) * 100 if rate is not None else None
        else:
            data = json.loads(content)
            percent = data.get("totals", {}).get("percent_covered")
            if percent is None:
                percent = data.get("total", {}).get("lines", {}).get("pct")
        if percent is not None and 0 <= float(percent) <= 100:
            return {"file": path, "percent": round(float(percent), 2)}
    except (ValueError, TypeError, AttributeError, ET.ParseError):
        pass
    return None
