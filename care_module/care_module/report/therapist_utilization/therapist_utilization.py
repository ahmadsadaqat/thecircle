from care_module.reporting import report


def execute(filters=None):
    return report(2, filters or {})
