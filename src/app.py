"""Application entry point: python app.py  (Part 1)."""
import os
from flask import Flask
from config import Config
from controllers import BLUEPRINTS
from controllers.helpers import register_filters
from controllers.middleware import register_middleware
from controllers.exam_controller import start_deadline_worker
import models as m


def create_app():
    app = Flask(__name__, template_folder=Config.TEMPLATE_FOLDER, static_folder=Config.STATIC_FOLDER)
    app.config.from_object(Config)
    register_filters(app)
    register_middleware(app)
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)
    return app


app = create_app()

if __name__ == '__main__':
    m.init_db(seed=os.environ.get('QUIZ_NO_DEMO')!='1')
    stop=start_deadline_worker()
    try:
        app.run(host=os.getenv('QUIZ_HOST','127.0.0.1'),port=int(os.getenv('QUIZ_PORT','8000')),debug=False,use_reloader=False)
    finally:
        stop.set()
