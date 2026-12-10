"""Controller layer. Importing this package registers every route on the Flask app.

auth_controller.py / admin_controller.py  -> Part 1
instructor_controller.py                  -> Part 2
exam_controller.py                        -> Part 3
bonus_controller.py                       -> Part 4
"""
from ..core.app import app, LOGIN_FAILURES  # noqa: F401
from . import auth_controller, admin_controller, instructor_controller, exam_controller, bonus_controller  # noqa: F401
from .exam_controller import expire_overdue, start_deadline_worker, finalize, if_expired  # noqa: F401
