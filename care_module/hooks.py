app_name = "care_module"
app_title = "Care Module"
app_publisher = "NEXO 4 ERP"
app_description = "Therapy scheduling and progress tracking for The Circle"
app_email = "demo@example.invalid"
app_license = "custom"
required_apps = ["erpnext", "hrms"]
after_install = "care_module.setup.configure"
after_migrate = "care_module.setup.configure"
fixtures = [{"dt": "Role", "filters": [["name", "in", ["Care Manager","Care Coordinator","Therapist","Care Accounts"]]]}]
doctype_js = {"Employee": "public/js/employee.js"}
permission_query_conditions = {
    "Therapy Schedule": "care_module.access.schedule_sql",
    "Child Profile": "care_module.access.child_sql",
    "Session Progress Note": "care_module.access.note_sql",
    "Makeup Session": "care_module.access.makeup_sql",
}
has_permission = {dt: "care_module.access.check" for dt in permission_query_conditions}
doc_events = {
    "Employee": {"validate": "care_module.availability.validate_employee"},
    "Therapy Schedule": {"on_trash": "care_module.controllers.prevent_delete"},
    "Makeup Session": {"on_trash": "care_module.controllers.prevent_delete"},
}
