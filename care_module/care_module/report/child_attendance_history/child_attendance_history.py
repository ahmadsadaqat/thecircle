from care_module.reporting import report


def execute(filters=None):
    return report(1, filters or {})
