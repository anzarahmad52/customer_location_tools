from __future__ import annotations

import re
import requests
import frappe

NOMINATIM_UA = "ERPNext-Customer-Location-Tools"


def _http_get_final_url(url: str) -> str:
    """Expand short links if server can reach them."""
    u = (url or "").strip()
    if not u:
        return u
    if not (u.startswith("http://") or u.startswith("https://")):
        return u
    try:
        r = requests.get(u, headers={"User-Agent": NOMINATIM_UA}, timeout=12, allow_redirects=True)
        return (r.url or u).strip()
    except Exception:
        return u


def _nominatim_get(url: str) -> dict | list:
    r = requests.get(url, headers={"User-Agent": NOMINATIM_UA}, timeout=12)
    r.raise_for_status()
    return r.json()


def _parse_lat_lng_from_text(text: str) -> tuple[float, float] | None:
    """
    Supports many formats:
    - "24.7136,46.6753"
    - ".../@24.7136,46.6753,17z"
    - "...@24.7136,46.6753"
    - "...?q=24.7136,46.6753"
    - "...&ll=24.7136,46.6753"
    - "...!3d24.7136!4d46.6753"
    - "...?api=1&query=24.7136,46.6753"
    """
    if not text:
        return None

    t = (text or "").strip()

    m = re.search(r"(-?\d{1,3}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)", t)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"/@(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)", t)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"@(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)", t)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"[?&]q=(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)", t)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"[?&]ll=(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)", t)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"[?&](?:query|center)=(-?\d{1,3}\.\d+),(-?\d{1,3}\.\d+)", t)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"!3d(-?\d{1,3}\.\d+)!4d(-?\d{1,3}\.\d+)", t)
    if m:
        return float(m.group(1)), float(m.group(2))

    return None


def _guess_city_from_display_name(display_name: str) -> str:
    """Soft fallback if Nominatim didn't give a city."""
    dn = (display_name or "").strip()
    if not dn:
        return ""
    parts = [p.strip() for p in dn.split(",") if p.strip()]
    if len(parts) >= 3:
        return parts[2]
    return ""


def _country_value(country: str) -> str:
    """
    Address.country is Link to Country.
    If value doesn't exist, return "" to avoid LinkValidationError.
    """
    c = (country or "").strip()
    if not c:
        return ""

    mapping = {
        "السعودية": "Saudi Arabia",
        "المملكة العربية السعودية": "Saudi Arabia",
        "KSA": "Saudi Arabia",
    }
    c = mapping.get(c, c)

    return c if frappe.db.exists("Country", c) else ""


@frappe.whitelist()
def reverse_geocode(lat: str | float, lng: str | float) -> dict:
    if lat in (None, "") or lng in (None, ""):
        return {"error": "Missing lat/lng"}

    try:
        url = (
            "https://nominatim.openstreetmap.org/reverse"
            f"?format=json&lat={lat}&lon={lng}&addressdetails=1"
        )
        data = _nominatim_get(url)
        addr = data.get("address", {}) or {}

        city = (
            addr.get("city")
            or addr.get("town")
            or addr.get("village")
            or addr.get("municipality")
            or ""
        )

        return {
            "postal_code": addr.get("postcode", "") or "",
            "city": city,
            "road": addr.get("road", "") or "",
            "suburb": addr.get("suburb", "") or addr.get("neighbourhood", "") or "",
            "state": addr.get("state", "") or "",
            "country": addr.get("country", "") or "",
            "display_name": data.get("display_name", "") or "",
        }
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "customer_location_tools.reverse_geocode")
        return {"error": str(e)}


@frappe.whitelist()
def resolve_location_input(location_input: str, customer: str | None = None) -> dict:
    if not (location_input or "").strip():
        return {"error": "Please paste a Google Maps link, coordinates, or a Plus Code."}

    raw = location_input.strip()
    expanded = _http_get_final_url(raw)

    parsed = _parse_lat_lng_from_text(expanded)
    if parsed:
        lat, lng = parsed
        geo = reverse_geocode(lat, lng)

        if customer and not geo.get("error"):
            addr_name = update_customer_address(customer=customer, lat=lat, lng=lng, geo=geo)
            geo["address_name"] = addr_name

        return {"lat": lat, "lng": lng, "geo": geo, "expanded_url": expanded}
    try:
        q = requests.utils.quote(expanded)
        url = f"https://nominatim.openstreetmap.org/search?format=json&q={q}&limit=1"
        results = _nominatim_get(url)

        if isinstance(results, list) and results:
            lat = float(results[0].get("lat"))
            lng = float(results[0].get("lon"))
            geo = reverse_geocode(lat, lng)

            if customer and not geo.get("error"):
                addr_name = update_customer_address(customer=customer, lat=lat, lng=lng, geo=geo)
                geo["address_name"] = addr_name

            return {"lat": lat, "lng": lng, "geo": geo, "expanded_url": expanded}

        return {
            "error": (
                "Could not resolve this input.\n"
                "- Best: paste coordinates 'lat,lng' OR a Google link containing '@lat,lng'.\n"
                "- Short Google links (maps.app.goo.gl) need server internet access to expand.\n"
                "- Short Plus Codes like 'RQ8R+7X Riyadh' usually won't resolve via Nominatim.\n"
                "  Use coordinates or a full map URL with @lat,lng."
            ),
            "expanded_url": expanded,
        }

    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "customer_location_tools.resolve_location_input")
        return {"error": str(e), "expanded_url": expanded}


def update_customer_address(customer: str, lat: float, lng: float, geo: dict) -> str:
    address_title = customer

    existing = frappe.db.sql(
        """
        SELECT a.name
        FROM `tabAddress` a
        JOIN `tabDynamic Link` dl ON dl.parent = a.name
        WHERE dl.link_doctype='Customer'
          AND dl.link_name=%s
          AND a.address_title=%s
        LIMIT 1
        """,
        (customer, address_title),
        as_dict=True,
    )
    address_name = existing[0]["name"] if existing else None

    road = (geo.get("road") or "").strip()
    suburb = (geo.get("suburb") or "").strip()
    city = (geo.get("city") or "").strip()
    state = (geo.get("state") or "").strip()
    pincode = (geo.get("postal_code") or "").strip()
    country = _country_value((geo.get("country") or "").strip())
    display_name = (geo.get("display_name") or "").strip()

    if not city:
        city = _guess_city_from_display_name(display_name)

    address_line1 = road or (display_name or "Customer Location")
    address_line2 = suburb

    if address_name:
        doc = frappe.get_doc("Address", address_name)
    else:
        doc = frappe.new_doc("Address")
        doc.address_title = address_title
        doc.address_type = "Billing"
        doc.append("links", {"link_doctype": "Customer", "link_name": customer})

    doc.address_line1 = address_line1
    doc.address_line2 = address_line2
    doc.city = city or ""
    doc.state = state
    doc.pincode = pincode
    doc.country = country or ""

    fieldnames = {df.fieldname for df in (doc.meta.fields or [])}
    if "custom_latitude" in fieldnames:
        doc.set("custom_latitude", str(lat))
    if "custom_longitude" in fieldnames:
        doc.set("custom_longitude", str(lng))

    if doc.is_new():
        doc.insert(ignore_permissions=True, ignore_mandatory=True)
    else:
        try:
            doc.save(ignore_permissions=True)
        except frappe.MandatoryError:
            frappe.db.set_value("Address", doc.name, "city", doc.city or "Riyadh")
            frappe.db.set_value("Address", doc.name, "address_line1", doc.address_line1)
            frappe.db.set_value("Address", doc.name, "address_line2", doc.address_line2)
            frappe.db.set_value("Address", doc.name, "state", doc.state)
            frappe.db.set_value("Address", doc.name, "pincode", doc.pincode)
            frappe.db.set_value("Address", doc.name, "country", doc.country)
            frappe.db.commit()
    if not frappe.db.get_value("Customer", customer, "customer_primary_address"):
        frappe.db.set_value("Customer", customer, "customer_primary_address", doc.name)

    if "customer_primary_address" in frappe.get_meta("Customer").get_valid_columns():
        pass  # already handled above

    return doc.name
