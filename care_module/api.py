from datetime import timedelta
import frappe
from frappe.utils import getdate, nowtime, date_diff
from care_module.access import OPS, roles, require, scope
from care_module.availability import day_info, minute, clock, INACTIVE, qualified, fits

SCHEDULE="Therapy Schedule"
COLUMNS="name branch child therapy_type therapist original_therapist therapy_room session_date start_time end_time duration session_type status is_substitute delivery_mode".split()


def clean(filters):
    raw = frappe.parse_json(filters or {})
    if not isinstance(raw,dict) or any(v is not None and not isinstance(v,str) for v in raw.values()):
        frappe.throw("Invalid filters.")
    return frappe._dict({k:v for k,v in raw.items() if v})


def dates(f, maximum=365):
    start,end=getdate(f.from_date),getdate(f.to_date)
    if not 0<=date_diff(end,start)<=maximum:
        frappe.throw("Invalid date range.")
    return [start+timedelta(days=i) for i in range((end-start).days+1)]


def events(f):
    require(*OPS,"Therapist")
    filters={k:f[k] for k in ("branch","therapy_type","therapist","therapy_room","status") if f.get(k)}
    if f.from_date and f.to_date:
        filters["session_date"]=["between",[f.from_date,f.to_date]]
    e=scope()
    if e is not None:
        if not e or (f.therapist and f.therapist!=e):
            return []
        filters["therapist"]=e
    rows=frappe.get_list(SCHEDULE,filters=filters,fields=COLUMNS,order_by="session_date,start_time",limit_page_length=0)
    ids=[r.name for r in rows]
    extras={}
    if ids:
        for p in frappe.get_all("Care Participant",filters={"parent":["in",ids]},fields=["parent","child"]):
            extras.setdefault(p.parent,[]).append(p.child)
    for r in rows:
        r.children=[r.child]+extras.get(r.name,[])
        r.session_date=str(r.session_date)
        r.start_time,r.end_time=clock(minute(r.start_time)),clock(minute(r.end_time))
    return [r for r in rows if not f.child or f.child in r.children]


def requests(f):
    require(*OPS)
    rows=frappe.get_list("Makeup Session",fields=["name","child","status","therapy_type","original_schedule",
        "original_therapist","replacement_date","replacement_time","replacement_schedule","replacement_therapist",
        "replacement_room"],order_by="child,original_therapist",limit_page_length=0)
    out=[]
    for row in rows:
        s=frappe.db.get_value(SCHEDULE,row.original_schedule,["branch","session_date"],as_dict=True)
        row.update(dict(branch=s.branch,missed_date=str(s.session_date),therapist=row.replacement_therapist or row.original_therapist))
        if any(f.get(k) and f[k]!=row.get(k) for k in ("branch","child","therapist","status","therapy_type")):
            continue
        if f.from_date and not getdate(f.from_date)<=getdate(s.session_date)<=getdate(f.to_date):
            continue
        out.append(row)
    return out


def resources(f):
    require(*OPS,"Therapist")
    people={}
    rooms={}
    e=scope()
    if e=="":
        return people,rooms
    for name in frappe.get_all("Employee",filters={"status":"Active","care_is_therapist":1},pluck="name"):
        if (e and name!=e) or (f.therapist and name!=f.therapist):
            continue
        emp=frappe.get_doc("Employee",name)
        if f.branch and emp.care_branch!=f.branch:
            continue
        if f.therapy_type and not qualified(emp,emp.care_branch,f.therapy_type):
            continue
        people[name]=emp
    for name in frappe.get_all("Therapy Room",filters={"active":1},pluck="name"):
        if f.therapy_room and name!=f.therapy_room:
            continue
        room=frappe.get_doc("Therapy Room",name)
        if f.branch and room.branch!=f.branch:
            continue
        if f.therapy_type and not fits(room,"permitted_therapies",room.branch,f.therapy_type):
            continue
        rooms[name]=room
    return people,rooms


@frappe.whitelist()
def options(branch: str, therapy_type: str):
    require(*OPS)
    people,rooms=resources(frappe._dict(branch=branch,therapy_type=therapy_type))
    return {"therapists":list(people),"rooms":list(rooms)}


@frappe.whitelist()
def roster(view: str, filters=None):
    require(*OPS,"Therapist")
    f=clean(filters)
    manage=bool(roles() & OPS)
    if view=="Makeup Roster":
        return dict(makeups=requests(f),manage=manage)
    days=dates(f,6)
    people,rooms=resources(f)
    rows=events(f)
    kids=frappe.get_list("Child Profile",filters={k:v for k,v in {"branch":f.branch,"name":f.child}.items() if v},
        fields=["name","child_name"],limit_page_length=0)
    names={k.name:k.child_name for k in kids}
    for r in rows:
        for child in r.children:
            if child not in names:
                names[child]=frappe.db.get_value("Child Profile",child,"child_name")
    info={}
    busy=[]
    if view in ("Room Roster","Therapist Roster"):
        # Availability ignores display filters. Never expose another therapist's appointment details.
        if view=="Therapist Roster":
            info={key:{str(day):day_info(emp,day) for day in days} for key,emp in people.items()}
        field="therapy_room" if view=="Room Roster" else "therapist"
        ids=list(rooms if field=="therapy_room" else people)
        if ids:
            for x in frappe.get_all(SCHEDULE,filters={field:["in",ids],"session_date":["between",[days[0],days[-1]]],
                    "status":["not in",INACTIVE]},fields=[field,"session_date","start_time","end_time"]):
                busy.append([x[field],str(x.session_date),minute(x.start_time),minute(x.end_time)])
    return dict(events=rows,dates=list(map(str,days)),children=names,manage=manage,availability=info,busy=busy,
        therapists={k:v.employee_name for k,v in people.items()},rooms={k:v.room_name for k,v in rooms.items()},
        branches={**{k:v.care_branch for k,v in people.items()},**{k:v.branch for k,v in rooms.items()}},
        therapy_names=dict(frappe.get_all("Therapy Type",fields=["name","therapy_name"],as_list=True)),
        duration=frappe.db.get_value("Therapy Type",f.therapy_type,"duration") if f.therapy_type else 45)


@frappe.whitelist()
def history(child: str):
    require("Care Manager","Therapist")
    frappe.get_doc("Child Profile",child).check_permission("read")
    return frappe.get_list("Session Progress Note",filters={"child":child},
        fields=["name","session_date","therapy_type","progress_assessment"],order_by="session_date desc",limit_page_length=10)


def totals():
    require(*OPS,"Therapist")
    f=frappe._dict(from_date=str(getdate()),to_date=str(getdate()))
    rows=events(f)
    people,rooms=resources(f)
    current=minute(nowtime())
    busy=frappe.get_all(SCHEDULE,filters={"session_date":getdate(),"status":["not in",INACTIVE]},
        fields=["therapy_room","start_time","end_time"])
    taken={x.therapy_room for x in busy if minute(x.start_time)<=current<minute(x.end_time)}
    return [len(frappe.get_list("Child Profile",filters={"status":"Active"},limit_page_length=0)),len(people),
        *[sum(r.status==status for r in rows) for status in ("Scheduled","Completed","Child Absent")],
        frappe.db.count("Makeup Session",{"status":"Pending"}) if roles() & OPS else 0,len(set(rooms)-taken)]


def card(i):
    if "care_totals" not in frappe.flags:
        frappe.flags.care_totals=totals()
    route=[["List","Child Profile"],["care-therapist-roster"],["List",SCHEDULE],
           ["List",SCHEDULE],["List",SCHEDULE],["care-makeup-roster"],["care-room-roster"]][i]
    opts=[{"status":"Active"},{},*[{"status":s,"session_date":str(getdate())} for s in
          ("Scheduled","Completed","Child Absent")],{"status":"Pending"},{}][i]
    return dict(value=frappe.flags.care_totals[i],fieldtype="Int",route=route,route_options=opts)


@frappe.whitelist()
def card_0(**kwargs):
    return card(0)


@frappe.whitelist()
def card_1(**kwargs):
    return card(1)


@frappe.whitelist()
def card_2(**kwargs):
    return card(2)


@frappe.whitelist()
def card_3(**kwargs):
    return card(3)


@frappe.whitelist()
def card_4(**kwargs):
    return card(4)


@frappe.whitelist()
def card_5(**kwargs):
    return card(5)


@frappe.whitelist()
def card_6(**kwargs):
    return card(6)
