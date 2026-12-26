"""Create fictional data on a dedicated, empty local demo site only."""
from datetime import timedelta
import frappe
from frappe.utils import getdate
from care_module.actions import repeat, decide, replace
from care_module.availability import DAYS

COMPANY="The Circle Demo"
BRANCHES=["DHA","SMCHS"]


def insert(dt,**values):
    doc=frappe.new_doc(dt)
    doc.update(values)
    return doc.insert()


def guard():
    if frappe.session.user!="Administrator" or not frappe.local.site.endswith(".localhost") or not frappe.conf.get("care_demo"):
        frappe.throw("Use Administrator on a dedicated .localhost site with care_demo enabled.")


def seed():
    guard()
    if any(frappe.db.count(dt) for dt in ("Employee","Therapy Schedule","Child Profile","Therapy Room","Therapy Type")):
        frappe.throw("Start with an empty demo site. Existing records were left untouched.")
    today=getdate()
    start=today-timedelta(days=6)
    if not frappe.db.exists("Warehouse Type","Transit"):
        from erpnext.setup.setup_wizard.operations.install_fixtures import make_records, get_preset_records
        make_records(get_preset_records("Pakistan"))
    if not frappe.db.exists("Company",COMPANY):
        insert("Company",company_name=COMPANY,abbr="TCD",country="Pakistan",default_currency="PKR",
               chart_of_accounts="Standard",create_chart_of_accounts_based_on="Standard Template")
    for branch in BRANCHES:
        if not frappe.db.exists("Branch",branch):
            insert("Branch",branch=branch)
    if not frappe.db.exists("Gender","Female"):
        insert("Gender",gender="Female")
    first=start-timedelta(days=365)
    hl=insert("Holiday List",holiday_list_name="Circle demo calendar",from_date=first,
        to_date=today+timedelta(days=365),holidays=[dict(holiday_date=today+timedelta(days=250),description="Demo closure")])
    insert("Holiday List Assignment",applicable_for="Company",assigned_to=COMPANY,holiday_list=hl.name,
           from_date=first,naming_series="HR-HLA-.YYYY.-").submit()
    leave_type=insert("Leave Type",leave_type_name="Circle demo leave",is_lwp=1,include_holiday=1)
    for code,title in zip(["ST","OT","BT","PT"],["Speech","Occupational","Behavioural","Physical"]):
        insert("Therapy Type",therapy_name=title+" Therapy",therapy_code=code,duration=45,
               delivery_mode="Group" if code=="BT" else "Individual",active=1)
    staff=[]
    for i,name in enumerate(["Demo Noor","Demo Sara","Demo Iman","Demo Alia"]):
        branch=BRANCHES[i//2]
        emp=insert("Employee",first_name=name,company=COMPANY,status="Active",gender="Female",
            date_of_joining=first,date_of_birth="1994-03-10",branch=branch,care_is_therapist=1,
            care_days=",".join(DAYS),care_branch=branch,care_from="09:00:00",care_to="17:00:00",
            care_break_start="13:00:00",care_break_end="14:00:00",care_max_sessions=8,
            care_specializations=[dict(therapy_type=t) for t in (["ST","OT"] if i<2 else ["BT","PT"])])
        staff.append(emp.name)
    for code,branch,types in [("D1","DHA",["ST","OT"]),("D2","DHA",["ST","OT"]),("S1","SMCHS",["BT","PT"])]:
        insert("Therapy Room",room_name=branch+" Studio "+code,room_code=code,branch=branch,capacity=3,
            permitted_therapies=[dict(therapy_type=t) for t in types],active=1)
    kids=[]
    for i,(name,therapy,index) in enumerate([("Demo Aster","ST",0),("Demo River","OT",1),("Demo Robin","BT",2),
                                             ("Demo Sky","BT",2),("Demo Fern","PT",3)]):
        kid=insert("Child Profile",child_name=name,date_of_birth="2019-04-02",admission_date=first,
            branch=BRANCHES[index//2],guardian_name=f"Demo Guardian {i+1}",relationship="Parent",
            phone=f"+1202555010{i}",email=f"guardian{i}@example.invalid",emergency_contact="Demo family",
            therapies=[dict(therapy_type=therapy,therapist=staff[index])])
        kids.append(kid.name)

    def book(i,t,room,hour,day=start):
        return insert("Therapy Schedule",child=kids[i],branch=BRANCHES[t//2],therapist=staff[t],
            therapy_type=["ST","OT","BT","BT","PT"][i],therapy_room=room,session_date=day,
            start_time=hour,participants=[dict(child=kids[3])] if i==2 else [])

    initial=book(0,0,"D1","09:00:00")
    repeat(initial.name,str(start),str(today+timedelta(days=7)),list(DAYS))
    for i,t,room,hour in [(1,1,"D2","10:00:00"),(2,2,"S1","11:00:00"),(4,3,"S1","14:00:00")]:
        doc=book(i,t,room,hour)
        repeat(doc.name,str(start),str(today+timedelta(days=7)),list(DAYS))
    leave_day=start+timedelta(days=2)
    leave=insert("Leave Application",employee=staff[0],leave_type=leave_type.name,company=COMPANY,
        from_date=leave_day,to_date=leave_day,status="Approved",description="Fictional leave",
        leave_approver="Administrator",posting_date=start)
    leave.submit()
    missed=None
    for name in frappe.get_all("Therapy Schedule",filters={"session_date":["<=",today]},pluck="name"):
        s=frappe.get_doc("Therapy Schedule",name)
        day=getdate(s.session_date)
        if day==today and s.child==kids[4]:
            continue
        if day==leave_day and s.child==kids[0]:
            s.therapist=staff[1]
            s.reason="Cover for approved leave"
            s.save()
        if (day==today and s.child==kids[1]) or (day==start and s.child==kids[0]):
            s.status,s.reason="Child Absent","Family unavailable"
            if day==start:
                missed=s
        else:
            s.status="Completed"
        s.save()
    mu=insert("Makeup Session",child=kids[0],original_schedule=missed.name,reason=missed.reason)
    decide(mu.name,"Approved")
    replacement=replace(mu.name,str(start+timedelta(days=3)),"15:00:00",staff[0],"D1")
    doc=frappe.get_doc("Therapy Schedule",replacement)
    doc.status="Completed"
    doc.save()
    insert("Session Progress Note",child=kids[0],schedule=replacement,therapy_goals="Take turns",
           activities="Picture card game",observations="Three prompted turns",
           progress_assessment="Participated with fewer prompts",recommendations="Continue picture cards")
    absent=frappe.db.get_value("Therapy Schedule",{"child":kids[1],"status":"Child Absent"},"name")
    insert("Makeup Session",child=kids[1],original_schedule=absent,reason="Family unavailable")
    return dict(start=str(start),end=str(today),employees=staff,children=kids,makeup=mu.name,
                replacement=replacement,leave=leave.name,bookings=frappe.db.count("Therapy Schedule"))
