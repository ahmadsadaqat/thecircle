import frappe
from frappe.utils import getdate, add_days, date_diff
from care_module.access import require, OPS
from care_module.availability import lock, DAYS, participants, minute
from care_module.controllers import persist


def load(dt, name):
    require(*OPS)
    lock(dt,name)
    doc=frappe.get_doc(dt,name)
    doc.check_permission("write")
    return doc


def copy_booking(doc, date):
    new = frappe.new_doc("Therapy Schedule")
    for key in ("child","therapy_room","branch","therapy_type","start_time","therapist"):
        new.set(key,doc.get(key))
    new.session_date=date
    for row in doc.participants:
        new.append("participants",{"child":row.child})
    return new


@frappe.whitelist(methods=["POST"])
def repeat(name: str, start: str, end: str, weekdays):
    doc=load("Therapy Schedule",name)
    if doc.session_type!="Regular" or doc.status!="Scheduled":
        frappe.throw("Repeat a scheduled regular session.")
    selected=frappe.parse_json(weekdays)
    n=date_diff(end,start)
    if not selected or not set(selected)<=set(DAYS) or not 0 <= n <= 365:
        frappe.throw("Select weekdays and up to one year.")
    result=[]
    for i in range(n+1):
        day=getdate(add_days(start,i))
        if DAYS[day.weekday()] not in selected:
            continue
        existing=frappe.get_all("Therapy Schedule",filters={"child":doc.child,"therapy_type":doc.therapy_type,
            "session_date":day,"status":["not in",["Cancelled","Rescheduled"]]},fields=["start_time"])
        if any(minute(row.start_time)==minute(doc.start_time) for row in existing):
            continue
        result.append(copy_booking(doc,day).insert().name)
    return result


@frappe.whitelist(methods=["POST"])
def reschedule(name: str, date: str, start_time: str, reason: str, therapist: str | None=None, room: str | None=None):
    doc=load("Therapy Schedule",name)
    if doc.status!="Scheduled":
        frappe.throw("Only open bookings can be moved.")
    if doc.makeup_session:
        original=frappe.db.get_value("Makeup Session",doc.makeup_session,"original_schedule")
        missed=frappe.get_doc("Therapy Schedule",original)
        if getdate(date)<getdate(missed.session_date) or (getdate(date)==getdate(missed.session_date)
                and minute(start_time)<minute(missed.end_time)):
            frappe.throw("Replacement must follow the missed session.")
    new=copy_booking(doc,date)
    new.update(dict(start_time=start_time,therapist=therapist or doc.therapist,
        therapy_room=room or doc.therapy_room,original_therapist=doc.original_therapist,
        original_schedule=name,session_type=doc.session_type,makeup_session=doc.makeup_session,reason=reason))
    doc.status,doc.reason="Rescheduled",reason
    persist(doc,"move")
    return persist(new,"move").name


@frappe.whitelist(methods=["POST"])
def decide(name: str, decision: str):
    doc=load("Makeup Session",name)
    if (doc.status,decision) not in {("Pending","Approved"),("Pending","Rejected"),
                                     ("Pending","Expired"),("Approved","Expired")}:
        frappe.throw("Invalid approval transition.")
    doc.status=decision
    if decision!="Expired":
        doc.approval_status=decision
    return persist(doc,"decision").name


@frappe.whitelist(methods=["POST"])
def replace(name: str, date: str, start_time: str, therapist: str, room: str):
    doc=load("Makeup Session",name)
    if doc.status!="Approved" or doc.replacement_schedule:
        frappe.throw("An unused approved makeup is required.")
    s=frappe.get_doc("Therapy Schedule",doc.original_schedule)
    if getdate(date)<getdate(s.session_date) or (getdate(date)==getdate(s.session_date)
            and minute(start_time)<minute(s.end_time)):
        frappe.throw("Replacement must follow the missed session.")
    new=frappe.new_doc("Therapy Schedule")
    new.update(dict(child=doc.child,branch=s.branch,therapy_type=s.therapy_type,therapy_room=room,
        session_type="Makeup",original_schedule=s.name,makeup_session=name,session_date=date,
        start_time=start_time,therapist=therapist,original_therapist=s.original_therapist,reason=doc.reason))
    return persist(new,"replacement").name
