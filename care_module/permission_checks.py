"""Role checks with temporary local users on a freshly seeded demo."""
import frappe
from care_module.acceptance import ensure
from care_module.actions import decide
from care_module.api import history, roster
from care_module.demo import guard, insert
from care_module.reporting import report


def denied(fn):
    try:
        fn()
    except frappe.PermissionError:
        return
    raise AssertionError("Expected permission denial")


def run():
    guard()
    employee=frappe.db.get_value("Employee",{"first_name":"Demo Noor"},"name")
    ensure(employee and not frappe.db.get_value("Employee",employee,"user_id"),"Use the untouched demo.")
    completed=frappe.get_doc("Makeup Session",{"status":"Completed"})
    pending=frappe.get_doc("Makeup Session",{"status":"Pending"})
    note=history(completed.child)[0].name
    f=dict(from_date=str(frappe.db.get_value("Therapy Schedule",completed.original_schedule,"session_date")),
           to_date=str(frappe.db.get_value("Therapy Schedule",pending.original_schedule,"session_date")))
    frappe.db.savepoint("care_permissions")
    try:
        for role in ("Therapist","Care Coordinator","Care Accounts","Care Manager"):
            user=insert("User",first_name="Fictional",last_name=role,send_welcome_email=0,
                email="care-"+frappe.generate_hash(length=10)+"@example.com",roles=[dict(role=role)])
            if role=="Therapist":
                frappe.db.set_value("Employee",employee,"user_id",user.name)
            frappe.set_user(user.name)
            if role=="Therapist":
                ensure(len(frappe.get_list("Therapy Schedule",limit_page_length=0))==14,"Therapist workload")
                ensure(len(roster("Child Roster",f)["children"])==1,"Therapist children")
                ensure(len(history(completed.child))==1,"Own notes")
                denied(lambda:history(pending.child))
                denied(lambda:decide(pending.name,"Approved"))
                restricted=report(0,dict(f,therapist=pending.original_therapist))[1]
                ensure(all(r[2]==0 for r in restricted),"Report scope")
                denied(lambda:frappe.get_doc("Therapy Schedule",pending.original_schedule).check_permission("read"))
            if role in ("Care Accounts","Care Coordinator"):
                denied(lambda:history(completed.child))
                denied(lambda:frappe.get_doc("Session Progress Note",note).check_permission("read"))
            if role=="Care Accounts":
                denied(lambda:roster("Child Roster",f))
                denied(lambda:report(0,f))
                ensure(len(frappe.get_list("Therapy Type",fields=["session_fee"]))==4,"Fee access")
            if role=="Care Coordinator":
                decide(pending.name,"Approved")
                ensure(frappe.db.get_value("Makeup Session",pending.name,"status")=="Approved","Approval")
            if role=="Care Manager":
                ensure(len(history(completed.child))==1,"Supervisor notes")
            frappe.set_user("Administrator")
        return {"result":"PASS","roles_checked":4}
    finally:
        frappe.set_user("Administrator")
        frappe.db.rollback(save_point="care_permissions")
