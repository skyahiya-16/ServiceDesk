import json
from django.db.utils import OperationalError, ProgrammingError
from core.models import SystemMaster


def global_data(request):
    values = {"ADDRESS": "", "MOBILE": "", "EMAIL": "", "SOCIAL": "[]"}
    try:
        rows = SystemMaster.objects.filter(name__in=values.keys()).values_list("name", "value")
        for name, value in rows:
            values[name] = value
    except (OperationalError, ProgrammingError):
        pass

    try:
        social = json.loads(values["SOCIAL"]) if values["SOCIAL"] else []
    except (TypeError, ValueError):
        social = []

    return {
        "add": values["ADDRESS"],
        "mob": values["MOBILE"],
        "email": values["EMAIL"],
        "social": social,
    }
