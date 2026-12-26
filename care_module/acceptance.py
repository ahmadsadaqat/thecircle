"""Transactional integration checks for an untouched demo. No HTTP endpoint."""
from datetime import timedelta
import frappe
from frappe.utils import getdate
from care_module import actions, api
from care_module.availability import DAYS
from care_module.demo import guard, insert
from care_module.reporting import report, LABELS


def ensure(ok,message):
    if not ok:
        raise AssertionError(message)


def rejected(fn, expected):
    frappe.db.savepoint("care_rejected")
    try:
        fn()
    except frappe.ValidationError as exc:
        ensure(expected.lower() in str(exc).lower(),str(exc))
    else:
        raise AssertionError("Expected rejection: "+expected)
    finally:
        frappe.db.rollback(save_point="care_rejected")


def run():
    guard()
    frappe.db.savepoint("care_acceptance")
    try:
        return check_demo()
    finally:
        frappe.set_user("Administrator")
        frappe.db.rollback(save_point="care_acceptance")


def check_navigation():
    """Verify the actual Desk payload for the seeded demo administrator."""
    from frappe.boot import get_module_sidebars
    from frappe.desk.desktop import get_desktop_page
    from frappe.desk.doctype.dock.dock import resolve_dock
    from frappe.desk.doctype.sidebar.sidebar import get_module_landing_route

    pins = [item for item in resolve_dock().get("erpnext", []) if item["title"] == "The Circle"]
    ensure(len(pins) == 1 and pins[0]["link_type"] == "Workspace"
           and pins[0]["link_to"] == "Care Module", "The Circle workspace pin")
    sidebar = get_module_sidebars()["Care Module"]["items"]
    ensure(get_module_landing_route(sidebar) == "/desk/care-module", "Workspace route")
    page = get_desktop_page(frappe.as_json({"name": "Care Module", "public": 1}))
    shortcuts = page["shortcuts"]["items"]
    ensure([item["link_to"] for item in shortcuts] == [
        "File", "Therapy Schedule", "care-master-weekly-calendar", "Therapist Daily Performance"
    ], "Workspace shortcuts")
    ensure(shortcuts[-1].get("is_query_report"), "Daily performance report route")
    reports = [item["link_to"] for item in sidebar if item.get("link_type") == "Report"]
    ensure(len(reports) == 5, "Sidebar reports")
    for item in shortcuts:
        ensure(frappe.db.exists(item["type"], item["link_to"]), item["label"])
    for name in reports:
        ensure(frappe.db.exists("Report", name), name)
    return {"workspace": pins[0]["title"], "shortcuts": len(shortcuts), "reports": len(reports)}


def check_demo():
    check_navigation()
    count=frappe.db.count
    ensure([count(dt) for dt in ["Child Profile","Therapy Room","Therapy Type","Therapy Schedule"]]==[5,3,4,57],
           "Run on a freshly seeded demo.")
    staff=[frappe.db.get_value("Employee",{"first_name":name},"name") for name in ("Demo Noor","Demo Sara")]
    first=frappe.db.get_value("Therapy Schedule",{"session_type":"Regular","status":"Child Absent",
        "therapy_type":"ST"},"session_date")
    day=getdate(first)+timedelta(days=6)
    f=dict(from_date=str(first),to_date=str(day))
    for view in ("Master Weekly Calendar","Child Roster","Therapist Roster","Room Roster"):
        data=api.roster(view,f)
        ensure(len(data["events"])==29,view)
    ensure(len(api.roster("Makeup Roster")["makeups"])==2,"Makeup Roster")
    ensure(len(report(1,f)[1])==36,"Group attendance")
    ensure([len(report(i,f)[1]) for i in (2,3,4)]==[4,3,1],"Utilization or outstanding report")
    columns,rows=report(0,f)
    ensure([c["label"] for c in columns]==LABELS,"Incorrect performance columns")
    ensure([sum(r[i] for r in rows) for i in range(2,9)]==[29,24,1,1,2,26,1],"Incorrect performance totals")
    ensure(sum(r[7] for r in report(0,dict(f,period="Monthly"))[1])==26,"Monthly summary")
    ensure(report(0,dict(f,therapist=staff[0]))[1][2][9]=="N/A","Leave-only day")
    ensure(report(0,dict(f,therapist=staff[1]))[1][2][4]==1,"Substitute credit")
    if day==getdate():
        ensure(api.totals()[:6]==[5,4,1,2,1,1],"Workspace totals")
    done=frappe.get_doc("Makeup Session",{"status":"Completed"})
    note=api.history(done.child)[0]
    ensure(frappe.db.get_value("Session Progress Note",note.name,"schedule")==done.replacement_schedule,"Note")
    rejected(lambda: actions.replace(done.name,str(day),"16:00",staff[0],"D1"),"unused")
    rejected(lambda: insert("Makeup Session",original_schedule=done.original_schedule,child=done.child,
                            reason="Duplicate"),"already")
    substitute=frappe.get_doc("Therapy Schedule",{"is_substitute":1})
    rejected(lambda: insert("Makeup Session",original_schedule=substitute.name,child=substitute.child,
                            reason="Successful substitute"),"missed")
    kid=insert("Child Profile",child_name="Demo Test",date_of_birth="2020-02-01",branch="DHA",guardian_name="Demo",
        admission_date=first,phone="+12025550166",emergency_contact="Test",relationship="Parent",
        therapies=[dict(therapy_type="ST",therapist=staff[0])])

    def book(at,who,where,when=day,child=kid.name):
        return insert("Therapy Schedule",branch="DHA",therapy_room=where,therapist=who,session_date=when,
                      child=child,start_time=at,therapy_type="ST")

    rejected(lambda:book("09:05",staff[0],"D2"),"conflicting")
    rejected(lambda:book("09:05",staff[1],"D1"),"conflicting")
    rejected(lambda:book("09:05",staff[1],"D2",child=done.child),"conflicting")
    rejected(lambda:book("13:00",staff[0],"D2"),"Break")
    rejected(lambda:book("11:00",staff[0],"D2",getdate(first)+timedelta(days=2)),"Leave")
    rejected(lambda:book("11:00",staff[0],"S1"),"Room not permitted")
    doc=book("11:00",staff[0],"D2")
    future=str(day+timedelta(days=7))
    weekdays=[DAYS[day.weekday()]]
    series=actions.repeat(doc.name,str(day),future,weekdays)
    ensure(len(series)==1 and not actions.repeat(doc.name,str(day),future,weekdays),"Repeat idempotence")
    moved=actions.reschedule(series[0],future,"12:00","Family request")
    ensure(frappe.db.get_value("Therapy Schedule",moved,"original_schedule")==series[0],"Reschedule link")
    doc.status,doc.reason="Child Absent","Test absence"
    doc.save()
    mu=insert("Makeup Session",child=kid.name,reason=doc.reason,original_schedule=doc.name)
    actions.decide(mu.name,"Approved")
    repl=actions.replace(mu.name,str(day),"12:00",staff[0],"D2")
    new=frappe.get_doc("Therapy Schedule",repl)
    new.status="Completed"
    new.save()
    ensure(frappe.db.get_value("Makeup Session",mu.name,"status")=="Completed","Makeup sync")
    insert("Session Progress Note",schedule=repl,child=kid.name,therapy_goals="Demo",activities="Test",
           observations="Test",progress_assessment="Test")
    ensure(len(api.history(kid.name))==1,"Note history")
    if day==getdate():
        ensure(api.totals()[:6]==[6,4,1,3,2,1],"Updated workspace")
    return {"result":"PASS","weekly_assigned":29,"weekly_completed":26,"child_attendance_rows":36,
            "checks":"Rosters, reports, totals, leave, conflicts, repeat, reschedule, approvals, replacement, notes"}
