import json
from pathlib import Path
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import add_permission


def configure():
    fields = json.loads(Path(__file__).with_name("employee_fields.json").read_text())
    create_custom_fields({"Employee": fields}, update=True)
    for dt in ("Branch", "Employee"):
        for role in ("Care Manager", "Care Coordinator", "Therapist"):
            if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": role}):
                add_permission(dt, role, ptype="select")
    for dt, keys in (("Makeup Session", ["original_schedule", "child"]),
                     ("Session Progress Note", ["schedule", "child"])):
        frappe.db.add_unique(dt, keys)
    frappe.clear_cache(doctype="Employee")
