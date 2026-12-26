import frappe

OPS = {"Care Manager", "Care Coordinator"}


def roles(user=None):
    user = user or frappe.session.user
    return {"Care Manager"} if user == "Administrator" else set(frappe.get_roles(user))


def require(*allowed):
    if not roles().intersection(allowed):
        frappe.throw("Care access required.", frappe.PermissionError)


def employee(user=None):
    return frappe.db.get_value("Employee", {"user_id": user or frappe.session.user,
        "status": "Active", "care_is_therapist": 1})


def scope(user=None, notes=False):
    r = roles(user)
    if "Care Manager" in r or (not notes and "Care Coordinator" in r):
        return None
    if "Therapist" in r:
        return employee(user) or ""
    return ""


def schedule_sql(user=None, **kwargs):
    e = scope(user)
    return "" if e is None else ("`tabTherapy Schedule`.therapist=" + frappe.db.escape(e) if e else "1=0")


def note_sql(user=None, **kwargs):
    e = scope(user, True)
    return "" if e is None else ("`tabSession Progress Note`.therapist=" + frappe.db.escape(e) if e else "1=0")


def makeup_sql(user=None, **kwargs):
    return "" if roles(user) & OPS else "1=0"


def child_sql(user=None, **kwargs):
    e = scope(user)
    if e is None:
        return ""
    if not e:
        return "1=0"
    val = frappe.db.escape(e)
    return f"""(`tabChild Profile`.name in
      (select parent from `tabCare Assignment` where therapist={val})
      or `tabChild Profile`.name in (select child from `tabTherapy Schedule` where therapist={val})
      or `tabChild Profile`.name in (select p.child from `tabCare Participant` p
      join `tabTherapy Schedule` s on s.name=p.parent where s.therapist={val}))"""


def check(doc, user=None, permission_type=None, **kwargs):
    r = roles(user)
    if doc.doctype == "Makeup Session":
        return bool(r & OPS)
    e = scope(user, doc.doctype == "Session Progress Note")
    if e is None:
        return True
    if not e:
        return False
    if doc.doctype == "Child Profile":
        return bool(frappe.db.sql("select name from `tabChild Profile` where name=%s and " +
            child_sql(user), (doc.name,)))
    return doc.therapist == e or (doc.is_new() and doc.doctype == "Session Progress Note")
