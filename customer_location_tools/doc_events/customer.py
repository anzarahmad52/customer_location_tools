# /home/frappe/frappe-bench/apps/customer_location_tools/customer_location_tools/doc_events/customer.py
from __future__ import annotations

import frappe


def _to_float(val) -> float | None:
    try:
        if val in (None, ""):
            return None
        return float(val)
    except Exception:
        return None


def _get_coords(doc) -> tuple[float | None, float | None]:
    """
    Your confirmed fields:
    - custom_latitude
    - custom__longitude
    """
    lat = _to_float(getattr(doc, "custom_latitude", None))
    lng = _to_float(getattr(doc, "custom__longitude", None))
    return lat, lng


def _should_run(doc) -> bool:
    """
    Run when:
    - customer has lat/lng AND
    - (no primary address yet) OR (lat/lng changed)
    """
    if getattr(doc, "flags", None) and getattr(doc.flags, "in_auto_location_sync", False):
        return False

    lat, lng = _get_coords(doc)
    if lat is None or lng is None:
        return False

    # If no primary address → always create/update
    if not getattr(doc, "customer_primary_address", None):
        return True

    # If fields changed → update
    try:
        if doc.has_value_changed("custom_latitude") or doc.has_value_changed("custom__longitude"):
            return True
    except Exception:
        # in case has_value_changed not available in some context
        pass

    return False


def sync_customer_primary_address(doc, method=None):
    """
    Auto-create/update Customer Billing Address on save, based on stored lat/lng.

    - Uses your existing functions from customer_location_tools.api.location:
      reverse_geocode() + update_customer_address()
    - Address Title is Customer code (doc.name)
    - Address Type is Billing (handled inside update_customer_address)
    """
    if not doc or not getattr(doc, "name", None) or doc.name == "New Customer":
        return

    if not _should_run(doc):
        return

    lat, lng = _get_coords(doc)

    # prevent recursion in same request
    doc.flags.in_auto_location_sync = True

    try:
        from customer_location_tools.api import location as loc

        geo = loc.reverse_geocode(lat, lng)
        if not geo or geo.get("error"):
            # Don’t block saving; just log
            frappe.log_error(
                message=f"reverse_geocode failed for Customer {doc.name}: {geo}",
                title="customer_location_tools: reverse_geocode failed",
            )
            return

        # This will create/update Billing address (title = customer code)
        # and set customer_primary_address if empty (inside update_customer_address)
        loc.update_customer_address(customer=doc.name, lat=lat, lng=lng, geo=geo)

    except Exception:
        frappe.log_error(frappe.get_traceback(), "customer_location_tools: sync_customer_primary_address")
    finally:
        doc.flags.in_auto_location_sync = False
