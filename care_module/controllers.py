from contextvars import ContextVar
import frappe
from frappe.model.document import Document
from frappe.utils import getdate, cint
from care_module.access import require, roles, OPS, scope
from care_module.availability import check_booking, clock, minute, participants, qualified, lock

# Private capability only set while running one server-side workflow.
_action = ContextVar("care_action", default=None)


def persist(doc, action):
    token = _action.set((id(doc), action))
    try:
        return doc.insert() if doc.is_new() else doc.save()
    finally:
        _action.reset(token)


def authorized(doc, action):
    return _action.get() == (id(doc), action)


def prevent_delete(doc, method=None):
    if not frappe.flags.in_uninstall:
        frappe.throw("Keep the audit trail. Cancel or expire the booking instead.")


class Profile(Document):
    def onload(self):
        self.age = self.current_age()

    def current_age(self):
        birth, today = getdate(self.date_of_birth), getdate()
        return today.year - birth.year - ((today.month,today.day) < (birth.month,birth.day))

    def validate(self):
        birth = getdate(self.date_of_birth)
        today = getdate()
        if birth > today or getdate(self.admission_date) < birth:
            frappe.throw("Check birth and admission dates.")
        self.age = self.current_age()
        for a in self.therapies:
            if a.therapist and not qualified(frappe.get_doc("Employee",a.therapist),self.branch,a.therapy_type):
                frappe.throw("The assigned therapist must serve this branch and therapy.")


class Kind(Document):
    def validate(self):
        if not 1 <= cint(self.duration) <= 720:
            frappe.throw("Duration must be 1–720 minutes.")


class Room(Document):
    def validate(self):
        if cint(self.capacity) < 1:
            frappe.throw("Capacity must be positive.")


class Booking(Document):
    def validate(self):
        require(*OPS,"Therapist")
        old = self.get_doc_before_save()
        if not old:
            require(*OPS)
            if self.status != "Scheduled":
                frappe.throw("Create a scheduled booking first.")
            if not authorized(self,"replacement") and not authorized(self,"move"):
                if self.makeup_session or self.original_schedule or self.session_type != "Regular":
                    frappe.throw("Use the replacement or reschedule action.")
                self.original_therapist = self.therapist
            kind = frappe.get_doc("Therapy Type",self.therapy_type)
            if not kind.active:
                frappe.throw("This therapy is inactive.")
            self.delivery_mode, self.duration = kind.delivery_mode, kind.duration
        else:
            if old.status != "Scheduled":
                frappe.throw("This session has been closed.")
            protected = ("child","therapy_type","branch","session_type","original_therapist",
                         "makeup_session","original_schedule","duration","delivery_mode")
            if any((self.get(k) or "") != (old.get(k) or "") for k in protected) or participants(self)!=participants(old):
                frappe.throw("The booked treatment and participants cannot be changed.")
            if getdate(old.session_date)!=getdate(self.session_date) or minute(old.start_time)!=minute(self.start_time):
                frappe.throw("Use Reschedule to move a session.")
            if self.status=="Rescheduled" and not authorized(self,"move"):
                frappe.throw("Use Reschedule to create a linked new booking.")
            if not roles() & OPS:
                if old.therapist != scope() or self.status not in ("Completed","Child Absent") or any(
                    (self.get(k) or "") != (old.get(k) or "") for k in ("therapist","therapy_room","remarks")):
                    frappe.throw("Therapists can record only their own attendance.",frappe.PermissionError)
            if self.status=="Completed" and not roles() & OPS and (old.reason or "") != (self.reason or ""):
                frappe.throw("A therapist cannot edit the assignment reason.",frappe.PermissionError)
            if old.therapist != self.therapist or old.therapy_room != self.therapy_room:
                require(*OPS)
                if not (self.reason or "").strip():
                    frappe.throw("Give a reason for reassignment.")
            if self.status in ("Completed","Child Absent") and getdate(self.session_date)>getdate():
                frappe.throw("Attendance cannot be recorded in advance.")
        if self.status not in ("Scheduled","Completed","Child Absent","Cancelled","Rescheduled"):
            frappe.throw("Invalid status.")
        if self.status in ("Child Absent","Cancelled","Rescheduled") and not (self.reason or "").strip():
            frappe.throw("A reason is required.")
        self.is_substitute = int(self.therapist != self.original_therapist)
        start = minute(self.start_time)
        end = start + cint(self.duration)
        if end >= 1440 or end <= start:
            frappe.throw("Sessions must end on the same day.")
        self.start_time,self.end_time = clock(start),clock(end)
        if self.status not in ("Cancelled","Rescheduled"):
            check_booking(self)

    def on_update(self):
        if not self.makeup_session or self.status=="Rescheduled":
            return
        lock("Makeup Session",self.makeup_session)
        request = frappe.get_doc("Makeup Session", self.makeup_session)
        if request.status not in ("Approved","Scheduled") or request.child != self.child:
            frappe.throw("Invalid or used makeup entitlement.")
        status = {"Completed":"Completed","Cancelled":"Approved","Child Absent":"Expired"}.get(self.status,"Scheduled")
        update = dict(status=status,replacement_schedule=self.name,replacement_date=self.session_date,
                      replacement_time=self.start_time,replacement_room=self.therapy_room,replacement_therapist=self.therapist)
        if status=="Approved":
            update = {key:None for key in update}
            update["status"]="Approved"
        frappe.db.set_value("Makeup Session",request.name,update)


class Request(Document):
    def validate(self):
        require(*OPS)
        if not self.is_new():
            if not authorized(self,"decision"):
                frappe.throw("Use the approval or scheduling actions.")
            return
        lock("Therapy Schedule",self.original_schedule)
        s = frappe.get_doc("Therapy Schedule",self.original_schedule)
        if s.status!="Child Absent" or s.session_type!="Regular" or self.child not in participants(s):
            frappe.throw("Only a missed regular appointment qualifies.")
        if frappe.db.exists(self.doctype,{"child":self.child,"original_schedule":s.name}):
            frappe.throw("This child already has a makeup request for that session.")
        self.approval_status=self.status="Pending"
        self.original_therapist,self.therapy_type=s.original_therapist,s.therapy_type
        for key in ("replacement_date","replacement_time","replacement_therapist","replacement_room","replacement_schedule"):
            self.set(key,None)


class Note(Document):
    def validate(self):
        require("Care Manager","Therapist")
        s = frappe.get_doc("Therapy Schedule",self.schedule)
        s.check_permission("read")
        if s.status!="Completed" or self.child not in participants(s):
            frappe.throw("Select a completed session for this child.")
        if scope(notes=True) not in (None,s.therapist):
            frappe.throw("Only the delivering therapist or manager can write notes.",frappe.PermissionError)
        old=self.get_doc_before_save()
        if old and (old.schedule!=s.name or old.child!=self.child):
            frappe.throw("Cannot relink a clinical note.")
        self.therapist,self.therapy_type,self.session_date=s.therapist,s.therapy_type,s.session_date
