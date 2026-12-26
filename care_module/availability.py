from datetime import timedelta
import frappe
from frappe.utils import getdate, get_time, cint

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
INACTIVE = ("Cancelled", "Rescheduled")


def minute(value):
    if isinstance(value, timedelta):
        return int(value.total_seconds() // 60)
    t = get_time(value)
    return t.hour * 60 + t.minute


def clock(m):
    return f"{m // 60:02}:{m % 60:02}:00"


def overlaps(a, b, c, d):
    return a < d and c < b


def days(emp):
    return {s.strip() for s in (emp.care_days or "").split(",")}


def validate_employee(doc, method=None):
    if not doc.get("care_is_therapist"):
        return
    if not doc.care_branch or not doc.care_specializations or not days(doc) <= set(DAYS):
        frappe.throw("Set service branch, specializations and working days (Mon,Tue,…).")
    if not doc.care_from or not doc.care_to or minute(doc.care_from) >= minute(doc.care_to):
        frappe.throw("Set an increasing availability interval.")
    if doc.care_break_start or doc.care_break_end:
        if not (doc.care_break_start and doc.care_break_end and
                minute(doc.care_from) <= minute(doc.care_break_start) < minute(doc.care_break_end) <= minute(doc.care_to)):
            frappe.throw("The break must be within working hours.")
    if cint(doc.care_max_sessions) < 0:
        frappe.throw("Daily session limit cannot be negative.")


def day_info(emp, date):
    date = getdate(date)
    leave = frappe.db.exists("Leave Application", {"employee": emp.name, "docstatus": 1,
        "status": "Approved", "from_date": ["<=",date], "to_date": [">=",date]})
    attendance = frappe.db.get_value("Attendance", {"employee":emp.name, "docstatus":1,
        "attendance_date": date}, "status")
    if leave or attendance == "On Leave":
        return {"block":"Leave"}
    if attendance in ("Absent", "Half Day"):
        return {"block":attendance}
    if DAYS[date.weekday()] not in days(emp):
        return {"block":"Off duty"}
    shifts = frappe.get_all("Shift Assignment", filters={"employee":emp.name, "docstatus":1,
        "status":"Active", "start_date":["<=",date]}, fields=["shift_type","end_date"])
    names = {s.shift_type for s in shifts if not s.end_date or getdate(s.end_date) >= date}
    if not names and emp.get("default_shift"):
        names.add(emp.default_shift)
    start, end = minute(emp.care_from), minute(emp.care_to)
    windows = []
    for name in names:
        shift = frappe.get_cached_doc("Shift Type",name)
        a,b = minute(shift.start_time),minute(shift.end_time)
        if a < b and max(start,a) < min(end,b):
            windows.append([max(start,a),min(end,b)])
    return {"windows":windows if names else [[start,end]],
            "pause":[minute(emp.care_break_start), minute(emp.care_break_end)] if emp.care_break_start else None,
            "limit":cint(emp.care_max_sessions)}


def availability(info, a, b, count):
    if info.get("block"):
        return info["block"]
    if not any(x <= a < b <= y for x,y in info["windows"]):
        return "Outside working hours"
    if info["pause"] and overlaps(a,b,*info["pause"]):
        return "Break"
    if info["limit"] and count >= info["limit"]:
        return "Daily limit"
    return ""


def participants(doc):
    return [doc.child] + [p.child for p in doc.participants]


def lock(dt, name):
    if not name or not frappe.db.get_value(dt, name, "name", for_update=True):
        frappe.throw(f"Select an existing {dt}.")


def fits(resource, field, branch, therapy):
    return resource.branch == branch and resource.active and any(r.therapy_type == therapy for r in resource.get(field))


def qualified(emp, branch, therapy):
    return (emp.care_is_therapist and emp.status == "Active" and emp.care_branch == branch
            and any(r.therapy_type == therapy for r in emp.care_specializations))


def check_booking(doc):
    kids = participants(doc)
    if len(set(kids)) != len(kids) or (doc.delivery_mode == "Individual" and len(kids) != 1):
        frappe.throw("Use distinct children and only one for individual sessions.")
    for child in sorted(kids):
        lock("Child Profile",child)
        profile = frappe.get_doc("Child Profile", child)
        if profile.status != "Active" or profile.branch != doc.branch or not any(
                a.therapy_type == doc.therapy_type for a in profile.therapies):
            frappe.throw("Check the child's branch, active status and therapy assignment.")
    lock("Employee",doc.therapist)
    lock("Therapy Room",doc.therapy_room)
    emp = frappe.get_doc("Employee",doc.therapist)
    room = frappe.get_doc("Therapy Room",doc.therapy_room)
    if not qualified(emp,doc.branch,doc.therapy_type):
        frappe.throw("Choose a qualified active therapist at this branch.")
    if not fits(room,"permitted_therapies",doc.branch,doc.therapy_type) or room.capacity < len(kids):
        frappe.throw("Room not permitted, inactive or over capacity.")
    a,b = minute(doc.start_time),minute(doc.end_time)
    others = frappe.db.get_values("Therapy Schedule", filters={"session_date":doc.session_date,
        "status":["not in",INACTIVE],"name":["!=",doc.name or ""]},
        fieldname=["name","child","therapist","therapy_room","start_time","end_time"],for_update=True,as_dict=True)
    reason = availability(day_info(emp,doc.session_date),a,b,sum(r.therapist==doc.therapist for r in others))
    if reason:
        frappe.throw("Therapist unavailable — "+reason)
    for r in others:
        if not overlaps(a,b,minute(r.start_time),minute(r.end_time)):
            continue
        if r.therapist==doc.therapist or r.therapy_room==doc.therapy_room or r.child in kids or frappe.db.get_value(
                "Care Participant",{"parent":r.name,"child":["in",kids]},"name",for_update=True):
            frappe.throw("Conflicting child, room or therapist booking: "+r.name)
