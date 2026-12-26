from collections import defaultdict
import frappe
from frappe.utils import getdate
from care_module.api import clean, dates, events, requests, resources
from care_module.access import require, OPS
from care_module.availability import INACTIVE, day_info

LABELS = ["Date","Day","Assigned Sessions","Regular Completed","Substitutes","Makeup Session",
          "Client Absent","Total Completed","Therapist's Leave","Completion %"]


def performance(rows, days, leave, monthly=False):
    buckets={}
    for date in days:
        key=date.strftime("%Y-%m") if monthly else str(date)
        data=buckets.setdefault(key,[key,"Monthly" if monthly else date.strftime("%A"),0,0,0,0,0,0,0,"N/A"])
        data[8]+=leave.get(str(date),0)
    for r in rows:
        if r.status in INACTIVE:
            continue
        key=str(r.session_date)[:7] if monthly else str(r.session_date)
        data=buckets[key]
        data[2]+=1
        if r.status=="Completed":
            data[5 if r.session_type=="Makeup" else 4 if r.is_substitute else 3]+=1
        if r.status=="Child Absent":
            data[6]+=1
    for row in buckets.values():
        row[7]=sum(row[3:6])
        if row[2]:
            row[9]=f"{row[7]*100/row[2]:.2f}%"
    return list(buckets.values())


def table(labels,rows,integers=()):
    return ([dict(label=label,fieldname=f"c{i}",fieldtype="Int" if i in integers else "Data",
                  width=max(110,len(label)*9+18)) for i,label in enumerate(labels)],rows)


def report(index,filters):
    require(*OPS,*(["Therapist"] if index in (0,1,2) else []))
    f=clean(filters)
    days=dates(f)
    f.from_date,f.to_date=str(days[0]),str(days[-1])
    if index==4:
        return table(["Child","Therapist","Original date","Replacement","Status","Makeup"],
            [[r.child,r.therapist,r.missed_date,r.replacement_date,r.status,r.name] for r in requests(f)
             if r.status in ("Pending","Approved","Scheduled")])
    rows=events(f)
    if index==1:
        return table(["Child","Date","Therapy","Therapist","Status","Type","Schedule"],
            [[child,r.session_date,r.therapy_type,r.therapist,r.status,r.session_type,r.name]
             for r in rows for child in r.children if not f.child or f.child==child])
    people,rooms=resources(f)
    if index==0:
        leave=defaultdict(int)
        for day in days:
            for emp in people.values():
                if day_info(emp,day).get("block")=="Leave":
                    leave[str(day)]+=1
        return table(LABELS,performance(rows,days,leave,f.period=="Monthly"),range(2,9))
    room=index==3
    result=[]
    for key,res in (rooms if room else people).items():
        bookings=[r for r in rows if (r.therapy_room if room else r.therapist)==key and r.status not in INACTIVE]
        minutes=sum(r.duration for r in bookings)
        capacity=0
        for day in days:
            if room:
                capacity+=480
            else:
                info=day_info(res,day)
                slots={m for a,b in info.get("windows",[]) for m in range(a,b)}
                if info.get("pause"):
                    slots.difference_update(range(*info["pause"]))
                capacity+=len(slots)
        result.append([res.room_name if room else res.employee_name,len(bookings),minutes,capacity,
                       f"{minutes*100/capacity:.1f}%" if capacity else "N/A"])
    return table(["Room" if room else "Therapist","Sessions","Booked minutes","Open minutes","Utilization"],result,[1,2,3])
