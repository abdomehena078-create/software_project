"""Controller layer. One Flask Blueprint per teammate area.

auth_controller.py, admin_controller.py  -> Part 1
instructor_controller.py                 -> Part 2
exam_controller.py                       -> Part 3
bonus_controller.py                      -> Part 4
"""
from controllers.auth_controller import bp as auth_bp
from controllers.admin_controller import bp as admin_bp
from controllers.instructor_controller import bp as instructor_bp
from controllers.exam_controller import bp as exam_bp
from controllers.bonus_controller import bp as bonus_bp

BLUEPRINTS = [auth_bp, admin_bp, instructor_bp, exam_bp, bonus_bp]
