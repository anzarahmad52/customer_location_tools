// customer_location_tools/public/js/customer_location.js
// VERIFIED: No functions removed. Only enhanced to avoid hardcoded fieldnames for map/link fields
// and to keep correct python method paths.
//
// Your existing Customer fields/buttons:
// - custom_latitude
// - custom__longitude
// - custom_customer_location_map (HTML)
// - custom_get_current_location (Button)
// - custom_generate_google_link (Button)
// - custom_google_maps_link (HTML)
//
// Optional fields supported if they exist:
// - latitude / longitude (standard)
// - custom_longitude (single underscore)
// - google_maps_link (HTML) or google_map_link (Data)
// - branch_details (child table)
// - postal_code / city (standard fields)
// - custom_location_input (Data) + custom_resolve_location_input (Button) via fixtures

frappe.ui.form.on("Customer", {
  refresh(frm) {
    if (frm.fields_dict.branch_details) {
      frm.refresh_field("branch_details");
    }

    show_customer_map(frm);
    update_map_link(frm);
  },

  branch_details_add(frm) {
    if (frm.fields_dict.branch_details) {
      setTimeout(() => frm.refresh_field("branch_details"), 100);
    }
  },

  // -------- Standard button handlers (if standard Button fields exist) --------
  get_current_location(frm) {
    _handle_get_current_location(frm);
  },

  generate_map_link(frm) {
    _handle_generate_map_link(frm);
  },

  get_postal_code(frm) {
    _handle_get_postal_code(frm);
  },

  resolve_location_input(frm) {
    _handle_resolve_location_input(frm);
  },

  // -------- Your CUSTOM button handlers --------
  custom_get_current_location(frm) {
    _handle_get_current_location(frm);
  },

  custom_generate_google_link(frm) {
    _handle_generate_map_link(frm);
  },

  // Works once fixtures field exists
  custom_resolve_location_input(frm) {
    _handle_resolve_location_input(frm);
  },

  // -------- Coordinate field change handlers --------
  custom_latitude(frm) {
    show_customer_map(frm);
    update_map_link(frm);
  },
  custom_longitude(frm) {
    show_customer_map(frm);
    update_map_link(frm);
  },
  custom__longitude(frm) {
    show_customer_map(frm);
    update_map_link(frm);
  },

  latitude(frm) {
    show_customer_map(frm);
    update_map_link(frm);
  },
  longitude(frm) {
    show_customer_map(frm);
    update_map_link(frm);
  },
});

// -------------------- Core handlers --------------------

function _handle_get_current_location(frm) {
  if (!navigator.geolocation) {
    frappe.msgprint(__("Geolocation is not supported by your browser."));
    return;
  }

  navigator.geolocation.getCurrentPosition(
    (pos) => {
      const lat = pos.coords.latitude.toFixed(6);
      const lng = pos.coords.longitude.toFixed(6);

      set_lat_lng(frm, lat, lng);

      frappe.show_alert({ message: __("Location updated!"), indicator: "green" });
      show_customer_map(frm);
      update_map_link(frm);
    },
    (err) => frappe.msgprint(__("Unable to retrieve location: {0}", [err.message])),
    { enableHighAccuracy: true, timeout: 10000 }
  );
}

function _handle_generate_map_link(frm) {
  const { lat, lng } = get_lat_lng(frm);
  if (!lat || !lng) {
    frappe.msgprint(__("Please enter both Latitude and Longitude."));
    return;
  }
  update_map_link(frm);
  frappe.show_alert({ message: __("Google Maps link generated!"), indicator: "green" });
}

function _handle_get_postal_code(frm) {
  const { lat, lng } = get_lat_lng(frm);
  if (!lat || !lng) {
    frappe.msgprint(__("Please fill both latitude and longitude first."));
    return;
  }

  frappe.call({
    method: "customer_location_tools.api.location.reverse_geocode",
    args: { lat, lng },
    freeze: true,
    freeze_message: __("Fetching address info..."),
    callback: (r) => {
      const msg = r.message || {};
      if (msg.error) {
        frappe.msgprint(__("Error: {0}", [msg.error]));
        return;
      }

      if (msg.postal_code && frm.fields_dict.postal_code) frm.set_value("postal_code", msg.postal_code);
      if (msg.city && frm.fields_dict.city) frm.set_value("city", msg.city);

      frappe.show_alert({ message: __("Address info updated!"), indicator: "green" });
    },
  });
}

function _handle_resolve_location_input(frm) {
  const input = ((frm.doc.custom_location_input || "") + "").trim();
  if (!input) {
    frappe.msgprint(__("Please paste a Google Maps link, coordinates (lat,lng) or a Plus Code (with city)."));
    return;
  }

  if (!frm.doc.name) {
    frappe.msgprint(__("Please save the Customer first, then resolve location."));
    return;
  }

  frappe.call({
    method: "customer_location_tools.api.location.resolve_location_input",
    args: { location_input: input, customer: frm.doc.name },
    freeze: true,
    freeze_message: __("Resolving location..."),
    callback: (r) => {
      const res = r.message || {};
      if (res.error) {
        frappe.msgprint(res.error);
        return;
      }

      if (res.lat && res.lng) {
        set_lat_lng(frm, String(res.lat), String(res.lng));
      }

      const geo = res.geo || {};
      if (!geo.error) {
        if (geo.postal_code && frm.fields_dict.postal_code) frm.set_value("postal_code", geo.postal_code);
        if (geo.city && frm.fields_dict.city) frm.set_value("city", geo.city);
      }

      show_customer_map(frm);
      update_map_link(frm);

      if (geo.address_name) {
        frappe.show_alert({ message: __("Address updated: {0}", [geo.address_name]), indicator: "green" });
      } else {
        frappe.show_alert({ message: __("Location resolved!"), indicator: "green" });
      }
    },
  });
}

// -------------------- Helpers --------------------

function get_lat_lng(frm) {
  const lat = frm.doc.latitude || frm.doc.custom_latitude || null;
  const lng = frm.doc.longitude || frm.doc.custom_longitude || frm.doc.custom__longitude || null;
  return { lat, lng };
}

function set_lat_lng(frm, lat, lng) {
  if (frm.fields_dict.latitude) frm.set_value("latitude", lat);
  if (frm.fields_dict.longitude) frm.set_value("longitude", lng);

  if (frm.fields_dict.custom_latitude) frm.set_value("custom_latitude", lat);
  if (frm.fields_dict.custom_longitude) frm.set_value("custom_longitude", lng);
  if (frm.fields_dict.custom__longitude) frm.set_value("custom__longitude", lng);
}

function _detect_map_field(frm) {
  // Prefer your field if it exists, otherwise try common names
  const candidates = [
    "custom_customer_location_map",
    "customer_location_map",
    "google_map_html",
    "map_html",
  ];
  for (const f of candidates) {
    if (frm.fields_dict[f]) return f;
  }
  return null;
}

function _set_html_field(frm, fieldname, html) {
  if (!fieldname || !frm.fields_dict[fieldname]) return;
  frm.set_df_property(fieldname, "options", html);
}

function _detect_link_fields(frm) {
  // Return HTML field(s) and Data field(s) that could hold link
  const htmlCandidates = ["custom_google_maps_link", "google_maps_link"];
  const dataCandidates = ["google_map_link", "google_maps_url"];

  const htmlFields = htmlCandidates.filter((f) => frm.fields_dict[f]);
  const dataFields = dataCandidates.filter((f) => frm.fields_dict[f]);

  return { htmlFields, dataFields };
}

function update_map_link(frm) {
  const { lat, lng } = get_lat_lng(frm);
  if (!lat || !lng) return;

  const url = `https://www.google.com/maps?q=${lat},${lng}`;
  const html = `<a href="${url}" target="_blank" rel="noopener noreferrer" style="color: blue;">📍 ${__("View on Google Maps")}</a>`;

  const { htmlFields, dataFields } = _detect_link_fields(frm);

  // set all detected HTML link fields
  for (const f of htmlFields) {
    _set_html_field(frm, f, html);
  }

  // set all detected Data link fields
  for (const f of dataFields) {
    frm.set_value(f, url);
  }
}

function show_customer_map(frm) {
  const map_field = _detect_map_field(frm);
  if (!map_field) return;

  const { lat, lng } = get_lat_lng(frm);

  if (!lat || !lng) {
    frm.fields_dict[map_field].$wrapper.html(
      `<div style="color:gray;margin-top:10px;">${__("Enter latitude and longitude to view the map.")}</div>`
    );
    return;
  }

  const latNum = parseFloat(lat);
  const lngNum = parseFloat(lng);

  if (isNaN(latNum) || isNaN(lngNum)) {
    frm.fields_dict[map_field].$wrapper.html(
      `<div style="color:orange;margin-top:10px;">${__("Invalid latitude or longitude values.")}</div>`
    );
    return;
  }

  frm.fields_dict[map_field].$wrapper.html(`
    <div style="margin-top:10px;">
      <iframe
        width="100%"
        height="300"
        frameborder="0"
        style="border:0; border-radius:8px;"
        src="https://www.google.com/maps?q=${latNum},${lngNum}&z=15&output=embed"
        allowfullscreen>
      </iframe>
      <div style="margin-top:6px;font-size:12px;color:#666;">
        ${__("Coordinates")}: ${latNum.toFixed(6)}, ${lngNum.toFixed(6)}
      </div>
    </div>
  `);
}
