from care_module.reporting import report


def execute(filters=None):
    return report(0, filters or {})
